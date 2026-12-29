# ---------------------------------------------------------------------------- #
# DESCRIPTION: equalizer that learns the microphone, restored highs, de-esser
# ---------------------------------------------------------------------------- #

# DEPENDENCIES --------------------------------------------------------------- #
import numpy as np

from scipy.signal import butter, firwin, sosfilt

from modules.bandwidth_extender import BandwidthExtender
# ---------------------------------------------------------------------------- #

# LOGIC ---------------------------------------------------------------------- #
def toDb(power):
  return 10.0 * np.log10(np.maximum(power, 1e-12))

def fromDb(db):
  return 10.0 ** (np.asarray(db) / 20.0)

def blockLevelDb(audio):
  return float(toDb(np.mean(np.square(audio, dtype = np.float64))))

class StreamFilter:
  # keeps the filter state between blocks
  def __init__(self, sos):
    self.sos = np.atleast_2d(sos)
    self._state = np.zeros((len(self.sos), 2))

  def process(self, audio):
    output, self._state = sosfilt(self.sos, audio, zi = self._state)

    return output

class ToneMatcher:
  # learns how the microphone changes the voice and corrects it. the reference is the average
  # spectrum of speech (Byrne et al. 1994), similar for all talkers and languages
  THIRD_OCTAVE_DB = {
    100: 54.4, 125: 57.7, 160: 56.8, 200: 60.2, 250: 60.3, 315: 59.0, 400: 62.1, 500: 62.1, 630: 60.5,
    800: 56.8, 1000: 53.7, 1250: 53.0, 1600: 52.0, 2000: 48.7, 2500: 48.1, 3150: 46.8, 4000: 45.6,
    5000: 44.5, 6300: 44.3, 8000: 43.7, 10000: 43.4
  }
  CENTERS = (125, 200, 315, 500, 800, 1250, 2000, 3150, 5000, 8000)
  # less boom and box, which mask the words, more presence
  ENHANCE_DB = (-3, -3, -4, -4, -3, 0, 1, 3, 4, 4)
  # little boost where a high voice has only rumble, little cut where a good microphone has air
  MAX_BOOST_DB = (3, 5, 8, 8, 8, 8, 10, 14, 18, 20)
  MAX_CUT_DB = (12, 12, 12, 12, 10, 10, 8, 8, 6, 4)
  # talkers differ from the average by about this much, that part stays
  TOLERANCE_DB = 1.0
  WIDTH = 2.0 ** (1.0 / 3.0)
  UPDATE_BLOCKS = 25
  LEARN_BLOCKS = 100
  WINDOW_BLOCKS = 1000
  STEP_DB = 1.5

  def __init__(self, settings):
    self._settings = settings
    self._referenceDb = self._reference()

    frequencies = np.fft.rfftfreq(2 * settings.blockSize, 1.0 / settings.sampleRate)
    self._masks = np.array([
      (frequencies >= center / self.WIDTH) & (frequencies < center * self.WIDTH) for center in self.CENTERS
    ], dtype = np.float64)
    self._window = np.hanning(2 * settings.blockSize)
    self._history = np.zeros(2 * settings.blockSize)
    self._power = np.zeros(len(self.CENTERS))
    self._blocks = 0
    self._gainsDb = np.zeros(len(self.CENTERS))

    # neighboring filters overlap, so the wanted curve is solved into their real gains
    responses = np.array([self._responseDb(6.0 * row) / 6.0 for row in np.eye(len(self.CENTERS))])
    self._solver = np.linalg.inv(responses.T)
    self._filter = StreamFilter(self._design(self._gainsDb))

  def _reference(self):
    centers = np.array(list(self.THIRD_OCTAVE_DB))
    power = 10.0 ** (np.array(list(self.THIRD_OCTAVE_DB.values())) / 10.0)
    indexes = np.searchsorted(centers, self.CENTERS)

    # a band covers its third of an octave and half of each neighbor
    return toDb(power[indexes] + 0.5 * power[indexes - 1] + 0.5 * power[indexes + 1]) + self.ENHANCE_DB

  def _design(self, gainsDb):
    # rbj peaking filters, at 0 dB they change nothing
    omega = 2.0 * np.pi * np.array(self.CENTERS) / self._settings.sampleRate
    amplitude = 10.0 ** (gainsDb / 40.0)
    alpha = np.sin(omega) / (2.0 * 1.6)
    sos = np.stack([
      1.0 + alpha * amplitude, -2.0 * np.cos(omega), 1.0 - alpha * amplitude,
      1.0 + alpha / amplitude, -2.0 * np.cos(omega), 1.0 - alpha / amplitude
    ], axis = 1)

    return sos / sos[:, 3:4]

  def _responseDb(self, gainsDb):
    sos = self._design(gainsDb)
    delay = np.exp(-2j * np.pi * np.array(self.CENTERS) / self._settings.sampleRate)[:, None] ** np.arange(3)

    return 2.0 * toDb(np.abs(np.prod((delay @ sos[:, :3].T) / (delay @ sos[:, 3:].T), axis = 1)))

  def process(self, audio):
    # works before the denoiser but learns after it, because the network erases consonants from a
    # dull voice and removes the hiss raised here
    return self._filter.process(audio)

  def learn(self, audio, isVoiced):
    self._history = np.concatenate([self._history[len(audio):], audio])

    if isVoiced:
      # the gain of the equalizer is taken back out, to see the microphone itself
      spectrum = np.abs(np.fft.rfft(self._history * self._window)) ** 2
      power = 10.0 ** (-self._gainsDb / 10.0) * (self._masks @ spectrum)
      self._blocks += 1
      self._power += (power - self._power) / min(self._blocks, self.WINDOW_BLOCKS)

      # a second of speech before the first move, a few vowels are not enough
      if self._blocks >= self.LEARN_BLOCKS and self._blocks % self.UPDATE_BLOCKS == 0:
        self._retune()

  def _retune(self):
    errorDb = self._referenceDb - toDb(self._power)
    errorDb -= np.median(errorDb)

    # a band this low was never recorded, boosting it brings only hiss
    errorDb *= np.clip((36.0 - errorDb) / 12.0, 0.0, 1.0)

    # averaged with the neighbors, to follow the microphone and not a single vowel
    errorDb = np.convolve(np.pad(errorDb, 1, mode = "edge"), (0.2, 0.6, 0.2), mode = "valid")
    errorDb = np.sign(errorDb) * np.maximum(np.abs(errorDb) - self.TOLERANCE_DB, 0.0)
    wantedDb = np.clip(self._settings.toneStrength * errorDb, -np.array(self.MAX_CUT_DB), self.MAX_BOOST_DB)

    # a small step stays inaudible
    self._gainsDb += np.clip(wantedDb - self._gainsDb, -self.STEP_DB, self.STEP_DB)
    self._filter.sos = self._design(self._solver @ self._gainsDb)

class AirRestorer:
  # adds the band above 8 kHz, only as much as the microphone has lost
  FACTOR = 3
  TAPS = 97
  DELAY_SAMPLES = (TAPS - 1) // 2 + BandwidthExtender.DELAY_SAMPLES
  # level of 8-16 kHz against 1-4 kHz. clean voices measured from -7 to -28 dB
  TARGET_DB = -13.0
  MAX_GAIN = 2.0
  # the network hisses along with vowels and breaths, so quiet moments of the new band are turned down further
  QUIET_DB = 12.0
  EXPANSION = 0.8
  LEARN_BLOCKS = 50
  WINDOW_BLOCKS = 500

  def __init__(self, settings):
    sampleRate = settings.sampleRate
    self._extender = BandwidthExtender()
    self._taps = firwin(self.TAPS, 7600.0, fs = sampleRate)[::-1]
    self._index = np.arange(self.TAPS)[:, None] + self.FACTOR * np.arange(settings.blockSize // self.FACTOR)
    self._history = np.zeros(self.TAPS - 1)
    self._delayed = np.zeros(self.DELAY_SAMPLES)
    middle = butter(2, (1000.0, 4000.0), btype = "band", fs = sampleRate, output = "sos")
    highs = butter(6, 8000.0, btype = "high", fs = sampleRate, output = "sos")
    self._reference = StreamFilter(middle)
    self._recorded, self._restored = StreamFilter(highs), StreamFilter(highs)
    self._powers = np.zeros(3)
    self._blocks = 0
    self._gain = 0.0
    self._level = 0.0
    # not computed while the cpu has no time for it. during a trial it is computed but not heard
    self.isAffordable = True
    self.isAudible = True

  def process(self, audio, isVoiced, isEnabled = True):
    padded = np.concatenate([self._history, audio])
    self._history = padded[1 - self.TAPS:]

    # the signal waits for the network even when the effect is off, because a changing delay clicks
    line = np.concatenate([self._delayed, audio])
    audio, self._delayed = line[:len(audio)], line[len(audio):]

    # one more block after the switch, to fade out instead of a cut
    if not self.isAffordable and self._level == 0.0:
      return audio

    restored = self._restored.process(self._extender.process(self._taps @ padded.take(self._index)))
    parts = (self._reference.process(audio), self._recorded.process(audio), restored)
    powers = [np.mean(part ** 2) for part in parts]

    if isVoiced:
      self._blocks += 1
      self._powers += (powers - self._powers) / min(self._blocks, self.WINDOW_BLOCKS)

      if self._blocks >= self.LEARN_BLOCKS:
        reference, recorded, added = self._powers
        missing = max(0.0, reference * 10.0 ** (self.TARGET_DB / 10.0) - recorded)
        self._gain += 0.02 * (min(self.MAX_GAIN, (missing / (added + 1e-12)) ** 0.5) - self._gain)

    if not isEnabled:
      self._gain = 0.0

    belowDb = min(0.0, float(toDb(powers[2]) - toDb(self._powers[2])) + self.QUIET_DB)
    previous, self._level = self._level, self._gain * float(fromDb(self.EXPANSION * belowDb))

    if not self.isAudible:
      self._level = 0.0

    return audio + np.linspace(previous, self._level, len(audio)) * restored

class DeEsser:
  # turns down sharp "s" and "sh", and only while they stick out
  def __init__(self, settings):
    self._settings = settings
    self._split = StreamFilter(butter(2, 5500.0, btype = "high", fs = settings.sampleRate, output = "sos"))
    self._gain = 1.0

  def process(self, audio):
    settings = self._settings
    high = self._split.process(audio)
    excessDb = blockLevelDb(high) - settings.deEssThresholdDb
    wanted = float(fromDb(-min(settings.deEssMaxDb, max(0.0, excessDb * 0.67))))
    gain = wanted if wanted < self._gain else self._gain + 0.3 * (wanted - self._gain)
    ramp = np.linspace(self._gain, gain, len(audio))
    self._gain = gain

    return audio + (ramp - 1.0) * high
# ---------------------------------------------------------------------------- #