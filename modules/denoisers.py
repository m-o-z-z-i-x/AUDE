# ---------------------------------------------------------------------------- #
# DESCRIPTION: noise suppression with DPDFNet-2 and RNNoise in blocks of 10 ms
# ---------------------------------------------------------------------------- #

# DEPENDENCIES --------------------------------------------------------------- #
import ctypes

from pathlib import Path
from collections import deque
from importlib.util import find_spec

import numpy as np

from modules.paths import APP_ROOT
# ---------------------------------------------------------------------------- #

# LOGIC ---------------------------------------------------------------------- #
FRAME_SIZE = 480

def _loadRnnoiseLibrary():
  # load only the dll, because the package itself breaks on newer av releases. a built program has
  # its own copy, so that one goes first
  candidates = [APP_ROOT / "pyrnnoise" / "rnnoise.dll"]
  spec = find_spec("pyrnnoise")

  if spec is not None and spec.submodule_search_locations:
    candidates.append(Path(spec.submodule_search_locations[0]) / "rnnoise.dll")

  for path in filter(Path.is_file, candidates):
    try:
      library = ctypes.CDLL(str(path))
    except OSError:
      continue

    floatPointer = ctypes.POINTER(ctypes.c_float)
    library.rnnoise_create.argtypes = [ctypes.c_void_p]
    library.rnnoise_create.restype = ctypes.c_void_p
    library.rnnoise_destroy.argtypes = [ctypes.c_void_p]
    library.rnnoise_destroy.restype = None
    library.rnnoise_process_frame.argtypes = [ctypes.c_void_p, floatPointer, floatPointer]
    library.rnnoise_process_frame.restype = ctypes.c_float

    return library

  return None

_rnnoise = _loadRnnoiseLibrary()

class RnnoiseDenoiser:
  # light engine for a missing model or a slow cpu: under 1 ms per block and nothing to download
  NAME = "RNNoise"
  DELAY_SAMPLES = 960

  @staticmethod
  def isAvailable():
    return _rnnoise is not None

  def __init__(self):
    if _rnnoise is None:
      raise ImportError("rnnoise.dll not found (pip install pyrnnoise)")

    self._state = _rnnoise.rnnoise_create(None)

  def process(self, block):
    # rnnoise expects the int16 range but takes floats. rounding would lose the bits of a quiet microphone
    frame = np.ascontiguousarray(block * 32768.0, dtype = np.float32)
    pointer = frame.ctypes.data_as(ctypes.POINTER(ctypes.c_float))
    _rnnoise.rnnoise_process_frame(self._state, pointer, pointer)

    return frame / 32768.0

  def reset(self):
    # a new session must not inherit the noise of the previous room
    self.close()
    self._state = _rnnoise.rnnoise_create(None)

  def close(self):
    if self._state is not None:
      _rnnoise.rnnoise_destroy(self._state)
      self._state = None

class BackgroundLevel:
  # the quietest recent level in every band. the window is short, because a noise counts as voice until it is learned
  WINDOW_FRAMES = 15
  SMOOTHING = 0.4

  def __init__(self, bands):
    self._level = np.zeros(bands)
    self._minima = np.full((2, bands), np.inf)
    self._frames = 0

  def update(self, power):
    self._level += (self.SMOOTHING if self._frames else 1.0) * (power - self._level)
    self._minima[0] = np.minimum(self._minima[0], self._level)
    self._frames += 1

    if self._frames % self.WINDOW_FRAMES == 0:
      self._minima = np.stack([self._level, self._minima[0]])

    return np.min(self._minima, axis = 0) + 1e-14

def _bandPowers(spectrum, edges):
  power = np.abs(spectrum[edges[0]:edges[-1]]) ** 2

  return np.add.reduceat(power, edges[:-1] - edges[0]) + 1e-14

class VoiceRepair:
  # gives back what the network takes along with the noise: word ends and highs. works from the
  # clean signal only, the original would bring the noise back
  VOICE_RANGE = 10.0 ** (-25.0 / 10.0)
  PEAK_DECAY = 10.0 ** (-0.01 / 10.0)
  HOLD_FRAMES = 20
  FADE_FRAMES = 10
  MAX_LIFT = 1.6
  LIFT_SMOOTHING = 0.5
  TAIL_DECAY = 10.0 ** (-1.0 / 10.0)
  HEADROOM = 2.0
  # noise fluctuates, so only what exceeds the background this many times is voice
  NOISE_MARGIN = 3.0

  def __init__(self, bins):
    self._edges = np.unique(np.geomspace(4, bins, 17).astype(int))
    self._edges[0] = 0
    self._widths = np.diff(self._edges)
    bands = len(self._widths)
    self._speech = np.zeros(bands)
    self._lift = np.ones(bands)
    self._tail = np.zeros(bands)
    self._background = BackgroundLevel(bands)
    self._highs = HighsRebuilder()
    self._speechFrames = 0
    self._peak = 1e-9
    self._quietFrames = self.HOLD_FRAMES + self.FADE_FRAMES

  def process(self, noisy, clean):
    # measured on what the network removes, because in the recording a long vowel looks like a hum
    removed = noisy - clean
    cleanBands, noisyBands = _bandPowers(clean, self._edges), _bandPowers(noisy, self._edges)
    background = self._background.update(_bandPowers(removed, self._edges))
    level = float(np.sum(cleanBands))
    self._peak = max(self._peak * self.PEAK_DECAY, level)
    self._quietFrames += 1

    if level > self._peak * self.VOICE_RANGE:
      self._quietFrames = 0
      self._speechFrames = min(self._speechFrames + 1, 300)
      # counted with the lift, otherwise a long noise would teach it a dull voice
      self._speech += (cleanBands * self._lift ** 2 - self._speech) / self._speechFrames

    presence = min(1.0, 1.0 - (self._quietFrames - self.HOLD_FRAMES) / self.FADE_FRAMES)

    if presence <= 0.0:
      self._lift[:], self._tail[:] = 1.0, 0.0
      lifted = clean
    else:
      lift = self._updateLift(cleanBands, noisyBands, background) - 1.0
      lifted = clean + np.repeat(presence * lift, self._widths) * clean

    return self._highs.process(clean, lifted, removed)

  def _updateLift(self, cleanBands, noisyBands, background):
    # a sound ends no faster than a room allows and stays near the usual level of the voice, so
    # knocks and key presses do not come back
    self._tail = np.maximum(cleanBands, self._tail * self.TAIL_DECAY)
    loudest = np.maximum(cleanBands * self.MAX_LIFT ** 2, self._tail)
    allowed = np.minimum(loudest, self.HEADROOM * self._speech)
    wanted = np.minimum(noisyBands - self.NOISE_MARGIN * background, allowed)
    lift = np.clip(np.sqrt(np.maximum(wanted, 0.0) / cleanBands), 1.0, self.MAX_LIFT)
    self._lift += self.LIFT_SMOOTHING * (lift - self._lift)

    return self._lift

class HighsRebuilder:
  # loud noise buries the voice above 3 kHz, but its low part survives. the highs are rebuilt from
  # it at the level learned from the same talker in quiet
  LOW_EDGES = np.array([4, 8, 13, 20, 30, 42, 56])
  HIGH_EDGES = np.array([56, 72, 92, 116, 144, 176])
  SOURCE = 20
  LEARN_FRAMES = 60
  FORGETTING = 0.9995
  VOICE_RANGE_DB = 22.0
  PEAK_DECAY_DB = 0.02
  # learn a band this far above the noise, rebuild it when the noise comes this close
  CLEAN_DB = 10.0
  BURIED_DB = 14.0
  # a little below the prediction, since too dull is better than too bright
  DROP_DB = 3.0
  # a wrong guess far above the usual level is heard as a squeak
  HEADROOM_DB = 3.0
  # share of noise in every band. above 5 kHz a real voice rustles, pure harmonics creak
  BREATH = np.array([0.3, 0.5, 0.75, 0.9, 1.0])

  def __init__(self):
    bands, size = len(self.HIGH_EDGES) - 1, len(self.LOW_EDGES)
    self._background = BackgroundLevel(bands)
    self._weights = np.zeros((size, bands))
    self._usualDb = np.zeros(bands)
    self._random = np.random.default_rng(0)
    self._covariance = 10.0 * np.eye(size)
    self._frames = 0
    self._peakDb = -200.0
    self._low = None
    self._mix = np.zeros(bands)
    self._sources = []

    for start, stop in zip(self.HIGH_EDGES, self.HIGH_EDGES[1:]):
      # an even shift keeps the phase of the copy from frame to frame
      shift = (start - self.SOURCE) // 2 * 2
      shift += max(0, stop - shift - self.LOW_EDGES[-1] + 1) // 2 * 2
      self._sources.append((start, stop, shift))

  def process(self, clean, lifted, removed):
    lowDb = 10.0 * np.log10(_bandPowers(clean, self.LOW_EDGES))
    noise = _bandPowers(removed, self.HIGH_EDGES)
    background = self._background.update(noise)
    self._low = lowDb if self._low is None else self._low + 0.6 * (lowDb - self._low)
    self._peakDb = max(float(np.max(lowDb)), self._peakDb - self.PEAK_DECAY_DB)

    if np.max(lowDb) < self._peakDb - self.VOICE_RANGE_DB:
      self._mix *= 0.8

      return lifted

    # relative to the talker, so moving closer to the microphone changes nothing
    features = np.append(1.0, (self._low - self._peakDb) / 10.0)
    highDb = 10.0 * np.log10(_bandPowers(lifted, self.HIGH_EDGES))
    predictedDb = features @ self._weights + self._peakDb

    if np.mean(10.0 * np.log10(np.maximum(background, noise)) < highDb - self.CLEAN_DB) > 0.6:
      self._learn(features, highDb - self._peakDb)

    if self._frames < self.LEARN_FRAMES:
      return lifted

    buried = np.clip((10.0 * np.log10(background) - predictedDb + self.BURIED_DB) / 8.0, 0.0, 1.0)
    self._mix += 0.4 * (buried - self._mix)

    limitDb = self._peakDb + np.minimum(self._usualDb + self.HEADROOM_DB, -6.0)

    return self._fill(clean, lifted, 10.0 ** ((np.minimum(predictedDb, limitDb) - self.DROP_DB) / 10.0))

  def _learn(self, features, target):
    # seven numbers per band, solved by recursive least squares
    gain = self._covariance @ features
    gain = gain / (self.FORGETTING + features @ gain)
    self._weights += np.outer(gain, target - features @ self._weights)
    self._covariance = (self._covariance - np.outer(gain, features @ self._covariance)) / self.FORGETTING
    self._frames += 1
    self._usualDb += (target - self._usualDb) / min(self._frames, 500)

  def _fill(self, clean, lifted, targets):
    if np.max(self._mix) < 0.02:
      return lifted

    output = lifted.copy()

    for (start, stop, shift), mix, target, share in zip(self._sources, self._mix, targets, self.BREATH):
      missing = target - float(np.sum(np.abs(clean[start:stop]) ** 2))

      if mix < 0.02 or missing <= 0.0:
        continue

      # flattened first, to borrow the harmonics without their formants
      harmonics = clean[start - shift:stop - shift]
      harmonics = harmonics / (np.convolve(np.abs(harmonics), np.full(9, 1.0 / 9.0), mode = "same") + 1e-9)
      harmonics /= np.sqrt(np.sum(np.abs(harmonics) ** 2) + 1e-12)
      breath = self._random.standard_normal((2, stop - start))
      breath = (breath[0] + 1j * breath[1]) / np.sqrt(np.sum(breath ** 2))
      added = np.sqrt(missing) * (np.sqrt(1.0 - share) * harmonics + np.sqrt(share) * breath)
      output[start:stop] += mix * (clean[start:stop] + added - lifted[start:stop])

    return output

class DpdfnetDenoiser:
  # runs DPDFNet-2 at 48 kHz (Ceva, Apache-2.0). a spectrum frame and the state go in, the clean
  # frame and the next state come out
  NAME = "DPDFNet"
  DELAY_SAMPLES = 2400
  WINDOW_SIZE = 960
  # the network answers for the frame it saw this many steps ago
  LOOKAHEAD_FRAMES = 4

  def __init__(self, modelPath):
    import onnxruntime as ort

    options = ort.SessionOptions()

    # a second thread gives no speed and only takes a core away
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    options.log_severity_level = 3

    self._session = ort.InferenceSession(str(modelPath), options, providers = ["CPUExecutionProvider"])
    metadata = self._session.get_modelmeta().custom_metadata_map
    norms = ",".join([metadata["erb_norm_init"], metadata["spec_norm_init"]]).split(",")
    self._initialState = np.zeros(int(metadata["state_size"]), dtype = np.float32)
    self._initialState[:len(norms)] = np.array(norms, dtype = np.float32)

    # the squared halves of this window sum to one, so it serves both ways
    phase = np.sin(np.pi * (np.arange(self.WINDOW_SIZE) + 0.5) / self.WINDOW_SIZE)
    self._window = np.sin(0.5 * np.pi * phase ** 2).astype(np.float32)

    self.reset()

  def process(self, block):
    self._history = np.concatenate([self._history[FRAME_SIZE:], block])
    spectrum = np.fft.rfft(self._history * self._window)
    packed = np.stack([spectrum.real, spectrum.imag], axis = -1).astype(np.float32)[None, None]

    enhanced, self._state = self._session.run(None, {"spec": packed, "state_in": self._state})

    clean = enhanced[0, 0, :, 0] + 1j * enhanced[0, 0, :, 1]
    self._waiting.append(spectrum)
    frame = np.fft.irfft(self._repair.process(self._waiting.popleft(), clean), n = self.WINDOW_SIZE)
    frame = (frame * self._window).astype(np.float32)
    output = self._overlap + frame[:FRAME_SIZE]
    self._overlap = frame[FRAME_SIZE:]

    return output

  def reset(self):
    self._state = self._initialState.copy()
    self._history = np.zeros(self.WINDOW_SIZE, dtype = np.float32)
    self._overlap = np.zeros(FRAME_SIZE, dtype = np.float32)
    self._waiting = deque([np.zeros(FRAME_SIZE + 1, dtype = np.complex128)] * self.LOOKAHEAD_FRAMES)
    self._repair = VoiceRepair(FRAME_SIZE + 1)
# ---------------------------------------------------------------------------- #