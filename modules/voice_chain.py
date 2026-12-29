# ---------------------------------------------------------------------------- #
# DESCRIPTION: voice chain that turns denoised speech into a level, clear signal
# ---------------------------------------------------------------------------- #

# DEPENDENCIES --------------------------------------------------------------- #
from dataclasses import dataclass

import numpy as np

from scipy.signal import butter

from modules.bandwidth_extender import BandwidthExtender
from modules.speech_detector import SpeechDetector
from modules.voice_tone import AirRestorer, DeEsser, StreamFilter, ToneMatcher, blockLevelDb, fromDb, toDb
# ---------------------------------------------------------------------------- #

# LOGIC ---------------------------------------------------------------------- #
@dataclass
class VoiceChainSettings:
  sampleRate: int = 48000
  blockSize: int = 480
  highPassEnabled: bool = True
  gateEnabled: bool = True
  enhancerEnabled: bool = True
  compressorEnabled: bool = True
  limiterEnabled: bool = True
  vadEnabled: bool = True
  highPassHz: float = 75.0
  # the gate quiets pauses, the vad mutes long ones. both wait, or the quiet ends of words get lost
  gateDepthDb: float = -10.0
  gateHoldMs: float = 250.0
  vadHoldMs: float = 700.0
  gateReleaseMs: float = 250.0
  # the leveler brings any microphone to this level first
  levelTargetDb: float = -20.0
  levelMinGainDb: float = -20.0
  levelMaxGainDb: float = 36.0
  toneStrength: float = 1.0
  deEssThresholdDb: float = -30.0
  deEssMaxDb: float = 8.0
  makeupDb: float = 3.0
  limiterCeiling: float = 0.92

class Leveler:
  # makes every word equally loud, even when the talker leans in or turns away. moves only on
  # speech, so pauses stay quiet
  RANGE_DB = 15.0
  # a quarter of a second joins the syllables of a word but keeps the words apart
  WINDOW_BLOCKS = 25
  FAST_BLOCKS = 50
  # forgets quickly, otherwise a quiet phrase after a loud one is not taken for speech
  PEAK_DECAY_DB = 0.06
  # per block. turning down is faster, because a loud word comes without warning
  FALL_DB = 0.8
  RISE_DB = 0.2
  FAST_RISE_DB = 0.5

  def __init__(self, settings):
    self._settings = settings
    self._peakDb = SpeechDetector.PEAK_START_DB
    self._power = 0.0
    self._blocks = 0
    self._gainDb = 0.0

  def process(self, audio, levelDb, isSpeech):
    settings = self._settings
    previousDb = self._gainDb

    if isSpeech:
      self._peakDb = max(levelDb, self._peakDb - self.PEAK_DECAY_DB)

      if levelDb > self._peakDb - self.RANGE_DB:
        self._blocks += 1
        self._power += (10.0 ** (levelDb / 10.0) - self._power) / min(self._blocks, self.WINDOW_BLOCKS)
        missingDb = settings.levelTargetDb - toDb(self._power)
        wantedDb = np.clip(missingDb, settings.levelMinGainDb, settings.levelMaxGainDb)
        rise = self.FAST_RISE_DB if self._blocks < self.FAST_BLOCKS else self.RISE_DB
        self._gainDb += float(np.clip(wantedDb - self._gainDb, -self.FALL_DB, rise))

    return audio * np.linspace(fromDb(previousDb), fromDb(self._gainDb), len(audio))

class MultibandCompressor:
  # holds body, words and consonants each at its own level. higher ratios fill the gaps between
  # syllables and cost clarity
  STEP = 48
  SPLITS = (250.0, 2500.0)
  # close to the level of each band in an equalized voice
  THRESHOLD_DB = np.array([-25.0, -23.0, -32.0])
  RATIO = np.array([1.6, 1.5, 1.4])
  KNEE_DB = 6.0
  ATTACK_MS = (10.0, 5.0, 2.0)
  RELEASE_MS = (160.0, 120.0, 70.0)

  def __init__(self, settings):
    self._settings = settings
    stepMs = self.STEP * 1000.0 / settings.sampleRate
    self._attack, self._release = (
      (1.0 - np.exp(-stepMs / np.array(times))).tolist() for times in (self.ATTACK_MS, self.RELEASE_MS)
    )
    self._blend = np.arange(self.STEP) / self.STEP
    self._gainsDb = [0.0] * 3
    self._powers = np.ones((2, 3))
    self._blocks = 0

    # linkwitz-riley splits, the bands add back up to a flat response
    def split(kind, frequency):
      sos = butter(2, frequency, btype = kind, fs = settings.sampleRate, output = "sos")

      return StreamFilter(np.tile(sos, (2, 1)))

    low, high = self.SPLITS
    self._filters = [
      split("low", low), split("high", low),
      split("low", high), split("high", high),
      split("low", high), split("high", high)
    ]

  def process(self, audio, isVoiced):
    lowPass, highPass, midPass, topPass, alignLow, alignHigh = self._filters
    body, rest = lowPass.process(audio), highPass.process(audio)

    # the body skips the second split, so an all-pass gives it the same phase
    body = alignLow.process(body) + alignHigh.process(body)
    bands = np.stack([body, midPass.process(rest), topPass.process(rest)])
    levelsDb = toDb(np.mean(bands.reshape(3, -1, self.STEP) ** 2, axis = 2)).T
    curve = self._curve(levelsDb - self.THRESHOLD_DB).T.tolist()

    # plain floats, because numpy is slow on single numbers
    points = [self._follow(*band) for band in zip(self._gainsDb, curve, self._attack, self._release)]
    self._gainsDb = [track[-1] for track in points]
    balanceDb = self._balance(levelsDb, points, isVoiced)[:, None]
    gains = fromDb(np.array(points) + self._settings.makeupDb + balanceDb)
    ramps = gains[:, :-1, None] + np.diff(gains, axis = 1)[:, :, None] * self._blend

    return np.sum(bands * ramps.reshape(3, -1), axis = 0)

  def _balance(self, levelsDb, points, isVoiced):
    # returns on average what was taken from every band, otherwise it would undo the equalizer
    previousDb = toDb(self._powers[0]) - toDb(self._powers[1])

    if isVoiced:
      power = 10.0 ** (levelsDb.T / 10.0)
      compressed = power * 10.0 ** (np.array(points)[:, 1:] / 10.0)
      passed = np.array([np.mean(power, axis = 1), np.mean(compressed, axis = 1)])
      self._blocks = min(self._blocks + 1, 500)
      self._powers += (passed - self._powers) / self._blocks

    return previousDb

  @staticmethod
  def _follow(gain, wanted, attack, release):
    track = [gain]

    for value in wanted:
      gain += (attack if value < gain else release) * (value - gain)
      track.append(gain)

    return track

  def _curve(self, overDb):
    knee = self.KNEE_DB
    curved = np.where(overDb < knee / 2, np.maximum(overDb + knee / 2, 0.0) ** 2 / (2 * knee), overDb)

    return -curved * (1.0 - 1.0 / self.RATIO)

class VoiceChain:
  # holds one block back, so the gate opens before a consonant and the limiter acts before a peak
  DELAY_BLOCKS = 1

  def __init__(self, settings = None):
    self.settings = settings or VoiceChainSettings()
    self.reset()

  def reset(self):
    settings = self.settings
    highPass = butter(4, settings.highPassHz, btype = "high", fs = settings.sampleRate, output = "sos")
    self._highPass = StreamFilter(highPass)
    self._detector = SpeechDetector(settings.blockSize * 1000.0 / settings.sampleRate)
    self._leveler = Leveler(settings)
    self._tone = ToneMatcher(settings)
    self._deEsser = DeEsser(settings)
    self.air = AirRestorer(settings) if BandwidthExtender.isAvailable() else None
    self._compressor = MultibandCompressor(settings)
    self._pending = np.zeros(settings.blockSize)
    self._gateGain = 1.0
    self._limiterGain = 1.0

  @property
  def delaySamples(self):
    return self.DELAY_BLOCKS * self.settings.blockSize + (self.air.DELAY_SAMPLES if self.air else 0)

  @property
  def isSpeaking(self):
    return self._detector.silenceMs < self.settings.vadHoldMs

  def updateSettings(self, **changes):
    for key, value in changes.items():
      if hasattr(self.settings, key):
        setattr(self.settings, key, value)

  def prepare(self, block):
    # corrects the microphone before the denoiser. a broken sample would stay in the filters
    # forever, so it is replaced with zero
    audio = np.nan_to_num(np.asarray(block, dtype = np.float64), nan = 0.0, posinf = 0.0, neginf = 0.0)

    if self.settings.highPassEnabled:
      audio = self._highPass.process(audio)

    if self.settings.enhancerEnabled:
      audio = self._tone.process(audio)

    return audio.astype(np.float32)

  def process(self, block):
    settings = self.settings
    audio = np.asarray(block, dtype = np.float64)
    levelDb = blockLevelDb(audio)
    isSpeech = self._detector.update(levelDb)

    # learn only from solid vowels, not from tails and breaths
    isVoiced = isSpeech and levelDb > self._detector.peakDb - 15.0

    if settings.compressorEnabled:
      audio = self._leveler.process(audio, levelDb, isSpeech)

    if settings.enhancerEnabled:
      self._tone.learn(audio, isVoiced)

    if self.air:
      audio = self.air.process(audio, isVoiced, settings.enhancerEnabled)

    if settings.enhancerEnabled:
      audio = self._deEsser.process(audio)

    if settings.compressorEnabled:
      audio = self._compressor.process(audio, isVoiced)

    current, self._pending = self._pending, audio

    return (current * self._gateRamp() * self._limiterRamp(current, audio)).astype(np.float32)

  def _gateRamp(self):
    settings = self.settings
    silenceMs = self._detector.silenceMs
    target = 1.0

    if settings.vadEnabled and silenceMs >= settings.vadHoldMs:
      target = 0.0
    elif settings.gateEnabled and silenceMs >= settings.gateHoldMs:
      target = float(fromDb(settings.gateDepthDb))

    # open within one block, close gently
    step = settings.blockSize * 1000.0 / settings.sampleRate / settings.gateReleaseMs
    gain = max(target, self._gateGain - step)
    ramp = np.linspace(self._gateGain, gain, settings.blockSize)
    self._gateGain = gain

    return ramp

  def _limiterRamp(self, current, upcoming):
    # both ends of the ramp fit the block, so the ceiling holds without clipping
    if not self.settings.limiterEnabled:
      self._limiterGain = 1.0

      return 1.0

    ceiling = self.settings.limiterCeiling
    currentGain, upcomingGain = (
      ceiling / max(float(np.max(np.abs(block))), ceiling) for block in (current, upcoming)
    )
    start = min(self._limiterGain, currentGain)
    self._limiterGain = min(currentGain, upcomingGain, start + 0.05)

    return np.linspace(start, self._limiterGain, len(current))
# ---------------------------------------------------------------------------- #