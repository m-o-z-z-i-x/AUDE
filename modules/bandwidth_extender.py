# ---------------------------------------------------------------------------- #
# DESCRIPTION: rebuilds the highs a cheap microphone never recorded
# ---------------------------------------------------------------------------- #

# DEPENDENCIES --------------------------------------------------------------- #
import numpy as np

from modules.paths import APP_ROOT
# ---------------------------------------------------------------------------- #

# LOGIC ---------------------------------------------------------------------- #
WEIGHTS_PATH = APP_ROOT / "res" / "bbwenet" / "bbwenet.npz"

def _slidingIndex(count, taps, step = 1):
  # windows picked by index come as one solid copy, which multiplies several times faster than a view
  return np.arange(taps)[:, None] + step * np.arange(count)

def _flatten(kernel):
  # turns (outputs, inputs, taps) into one matrix, oldest taps first
  return np.ascontiguousarray(kernel.transpose(0, 2, 1).reshape(len(kernel), -1))

class AdaptiveFilter:
  # a short filter rewritten by the network every 5 ms and crossfaded, so the change does not click
  GAIN_RANGE = 1.381551

  def __init__(self, weights, name, inputs, outputs, taps, frameSize):
    self._kernelWeight = weights[f"{name}.conv_kernel.weight"]
    self._kernelBias = weights[f"{name}.conv_kernel.bias"]
    self._gainWeight = weights[f"{name}.filter_gain.weight"]
    self._gainBias = weights[f"{name}.filter_gain.bias"]
    self._shape = (outputs, inputs, taps)
    self._index = _slidingIndex(frameSize, taps)
    self._fade = np.ones(frameSize, dtype = np.float32)
    overlap = frameSize // 2
    self._fade[:overlap] = 0.5 - 0.5 * np.cos((np.arange(overlap) + 0.5) * np.pi / overlap)
    self._kernel = np.zeros((outputs, inputs * taps), dtype = np.float32)
    self._history = np.zeros((inputs, taps - 1), dtype = np.float32)

  def process(self, signal, condition):
    outputs, inputs, taps = self._shape
    padded = np.concatenate([self._history, signal], axis = 1)
    self._history = padded[:, -(taps - 1):]

    kernel = (self._kernelWeight @ condition + self._kernelBias).reshape(outputs, inputs * taps)
    kernel /= 1e-6 + np.sqrt(np.sum(kernel ** 2, axis = 1, keepdims = True))
    kernel *= np.exp(self.GAIN_RANGE * np.tanh(self._gainWeight @ condition + self._gainBias))[:, None]

    windows = padded.take(self._index, axis = 1).reshape(inputs * taps, -1)
    previous = self._kernel @ windows
    self._kernel = kernel

    return previous + self._fade * (kernel @ windows - previous)

class EnvelopeShaper:
  # redraws the loudness contour, which folds new content above the old band
  def __init__(self, weights, name, pool):
    self._pool = pool
    self._byInput = np.concatenate([
      _flatten(weights[f"{name}.feature_alpha1_{kind}.weight"]) for kind in "ft"
    ], axis = 1)
    self._byHidden = _flatten(weights[f"{name}.feature_alpha2.weight"])
    self._condition = np.zeros(128, dtype = np.float32)
    self._envelope = np.zeros(21, dtype = np.float32)
    self._hidden = np.zeros(len(self._byHidden), dtype = np.float32)
    self._last = np.zeros(1, dtype = np.float32)

  def process(self, signal, condition):
    levels = np.log(np.abs(signal).reshape(-1, self._pool).sum(axis = 1) / self._pool + 0.5 ** 16)
    average = levels.sum(keepdims = True) / len(levels)
    envelope = np.concatenate([levels - average, average])

    hidden = self._byInput @ np.concatenate([self._condition, condition, self._envelope, envelope])
    hidden = np.maximum(hidden, 0.2 * hidden)
    contour = self._byHidden @ np.concatenate([self._hidden, hidden])
    self._condition, self._envelope, self._hidden = condition, envelope, hidden

    previous = contour[-1:]

    # every value covers two samples, the first one lies halfway to the previous value
    halfway = 0.5 * (contour + np.concatenate([self._last, contour[:-1]]))
    contour = np.exp(np.column_stack([halfway, contour])).ravel()
    self._last = previous

    return signal * contour

class BandwidthExtender:
  # port of BBWENet (Buethe, Valin 2025) to numpy. takes 16 kHz, returns 48 kHz with the band above 8 kHz filled in

  # group delay of the short filters in the upsampler
  DELAY_SAMPLES = 13
  # 128 taps are stored, but all except the last 40 are below -45 dB
  DOUBLE_TAPS = 40

  def __init__(self, path = WEIGHTS_PATH):
    with np.load(path) as archive:
      weights = self._weights = {name: archive[name].astype(np.float32) for name in archive.files}

    self._convolutions = [
      (_flatten(weights[f"feature_net.{name}.weight"]), weights[f"feature_net.{name}.bias"])
      for name in ("conv1", "conv2")
    ]
    self._halves = np.ascontiguousarray(weights["feature_net.tconv.weight"].transpose(2, 1, 0))
    self._doubleTaps = np.stack([
      weights[f"upsampler.hq_2x_up_{name}"].ravel()[-self.DOUBLE_TAPS:] for name in ("even", "odd")
    ])
    # three samples out of every two: two phases see the older window, the third is one sample ahead
    self._stretchTaps = np.zeros((3, 9), dtype = np.float32)
    self._stretchTaps[0, :8] = weights["upsampler.frac_01_24"].ravel()
    self._stretchTaps[1, :8] = weights["upsampler.frac_17_24"].ravel()
    self._stretchTaps[2, 1:] = weights["upsampler.frac_09_24"].ravel()
    self._doubleIndex = _slidingIndex(80, self.DOUBLE_TAPS)
    self._stretchIndex = _slidingIndex(80, 9, 2)
    self._window = np.sin((np.arange(320) + 0.5) * np.pi / 320).astype(np.float32)
    self._bands = self._bandMatrix()
    self.reset()

  @staticmethod
  def isAvailable():
    return WEIGHTS_PATH.is_file()

  def reset(self):
    weights = self._weights
    self._input = np.zeros(320, dtype = np.float32)
    self._spectrum = np.full(41, 1e-9, dtype = np.complex64)
    self._layers = [np.zeros(3 * 114, dtype = np.float32), np.zeros(3 * 128, dtype = np.float32)]
    self._memory = np.zeros(128, dtype = np.float32)
    self._upHistory = np.zeros((3, self.DOUBLE_TAPS - 1), dtype = np.float32)
    self._stretchHistory = np.zeros((3, 8), dtype = np.float32)
    self._filters = (
      AdaptiveFilter(weights, "af1", 1, 3, 15, 80),
      AdaptiveFilter(weights, "af2", 3, 3, 25, 160),
      AdaptiveFilter(weights, "af3", 3, 1, 15, 240)
    )
    self._shapers = (EnvelopeShaper(weights, "tdshape1", 8), EnvelopeShaper(weights, "tdshape2", 12))

  @staticmethod
  def _bandMatrix(count = 32, bins = 161):
    # triangles between rounded centers, the same as in training
    centers = np.round(np.append(np.arange(count - 1) * (bins - 1) / count, bins - 1))
    matrix = np.array([np.interp(np.arange(bins), centers, row) for row in np.eye(count)])

    return (matrix / matrix.sum(axis = 1, keepdims = True)).astype(np.float32)

  def _condition(self, block):
    self._input = np.concatenate([self._input[160:], block])
    spectrum = np.fft.rfft(self._input * self._window).astype(np.complex64)
    low = spectrum[:41] + 1e-9
    turn = low * np.conj(self._spectrum)
    turn /= np.abs(turn) + 1e-9
    self._spectrum = low
    features = np.concatenate([np.log(self._bands @ np.abs(spectrum) + 1e-9), turn.real[:41], turn.imag[:41]])

    value = features

    for index, (weight, bias) in enumerate(self._convolutions):
      self._layers[index] = np.concatenate([self._layers[index][len(value):], value])
      value = np.tanh(weight @ self._layers[index] + bias)

    # one frame of features drives two halves of 5 ms
    bias = self._weights["feature_net.tconv.bias"]

    return [self._remember(np.tanh(half @ value + bias)) for half in self._halves]

  def _remember(self, value):
    weights = self._weights
    byInput = weights["feature_net.gru.weight_ih_l0"] @ value + weights["feature_net.gru.bias_ih_l0"]
    byMemory = weights["feature_net.gru.weight_hh_l0"] @ self._memory + weights["feature_net.gru.bias_hh_l0"]
    reset, update = (1.0 / (1.0 + np.exp(-byInput[:256] - byMemory[:256]))).reshape(2, 128)
    candidate = np.tanh(byInput[256:] + reset * byMemory[256:])
    self._memory = update * self._memory + (1.0 - update) * candidate

    return self._memory

  def _double(self, signal):
    padded = np.concatenate([self._upHistory, signal], axis = 1)
    self._upHistory = padded[:, 1 - self.DOUBLE_TAPS:]
    phases = self._doubleTaps @ padded.take(self._doubleIndex, axis = 1)

    return phases.transpose(0, 2, 1).reshape(len(signal), -1)

  def _stretch(self, signal):
    padded = np.concatenate([self._stretchHistory, signal], axis = 1)
    self._stretchHistory = padded[:, -8:]
    phases = self._stretchTaps @ padded.take(self._stretchIndex, axis = 1)

    return phases.transpose(0, 2, 1).reshape(len(signal), -1)

  @staticmethod
  def _fold(signal):
    return signal * np.sin(np.log(np.abs(signal) + 1e-6))

  def process(self, block):
    block = np.asarray(block, dtype = np.float32)
    output = []

    for half, condition in enumerate(self._condition(block)):
      signal = self._filters[0].process(block[None, half * 80:(half + 1) * 80], condition)

      # the first channel passes through, the other two grow harmonics
      for resample, shaper, mixer in zip((self._double, self._stretch), self._shapers, self._filters[1:]):
        signal = resample(signal)
        channels = [signal[0], shaper.process(signal[1], condition), self._fold(signal[2])]
        signal = mixer.process(np.stack(channels), condition)

      output.append(signal[0])

    return np.concatenate(output)
# ---------------------------------------------------------------------------- #