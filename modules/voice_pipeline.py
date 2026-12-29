# ---------------------------------------------------------------------------- #
# DESCRIPTION: denoiser and voice chain together, one block in and one block out
# ---------------------------------------------------------------------------- #

# DEPENDENCIES --------------------------------------------------------------- #
import time

import numpy as np

from modules.denoisers import DpdfnetDenoiser, RnnoiseDenoiser
from modules.journal import exception, notice
from modules.language import tr
from modules.model_files import findModel
from modules.voice_chain import VoiceChain, VoiceChainSettings
# ---------------------------------------------------------------------------- #

# LOGIC ---------------------------------------------------------------------- #
class Comeback:
  # brings an expensive part back after an overload. it first runs unheard, and an overload or a failed trial
  # doubles the wait, since a sound that keeps changing is worse than a simple one
  TRIAL_BLOCKS = 200
  # a trial may fall behind by this many blocks, the output queue holds more
  TRIAL_LAG = 1.5
  MAX_REST_BLOCKS = 30000

  def __init__(self, restBlocks):
    self._rest = restBlocks
    self._wait = self._trialBlocks = 0
    self._lag = 0.0

  @property
  def isTrying(self):
    return self._trialBlocks > 0

  def postpone(self):
    self._trialBlocks = 0
    self._lag = 0.0
    self._wait = self._rest
    self._rest = min(2 * self._rest, self.MAX_REST_BLOCKS)

  def isResting(self):
    self._wait = max(0, self._wait - 1)

    return self._wait > 0

  def countTrial(self):
    # true after the last block of a trial
    self._trialBlocks = (self._trialBlocks + 1) % self.TRIAL_BLOCKS

    return self._trialBlocks == 0

  def hasFailed(self, cost):
    # an average is too slow here, a trial has to end before anybody hears it
    if not self.isTrying:
      return False

    self._lag = max(0.0, self._lag + cost - 1.0)

    if self._lag <= self.TRIAL_LAG:
      return False

    self.postpone()

    return True

class VoicePipeline:
  # two stages, each in a thread of its own: clean() removes the noise, shape() works on the voice. together they
  # take 65% of one core, and with every core busy one thread was late. a stage touches only its own state.
  # shares of realtime: up to the first a stage starts or passes a trial, past the second it gives something up
  STAGE_BUDGET = 0.9
  RUNNING_BUDGET = 0.97
  WARMUP_BLOCKS = 30
  AIR_REST_BLOCKS = 1000
  MODEL_REST_BLOCKS = 1500

  def __init__(self, sampleRate = 48000, blockSize = 480, modelPath = None, useModel = True):
    self._blockSeconds = blockSize / sampleRate
    self._blockSize = blockSize
    self.chain = VoiceChain(VoiceChainSettings(sampleRate = sampleRate, blockSize = blockSize))
    self.cleanLoad = self.shapeLoad = 0.0
    self._airReturn = Comeback(self.AIR_REST_BLOCKS)
    self._modelReturn = Comeback(self.MODEL_REST_BLOCKS)
    self._lightDenoiser = RnnoiseDenoiser() if RnnoiseDenoiser.isAvailable() else None
    self._model = self._loadModel(modelPath or findModel()) if useModel else None
    self._denoiser = self._model

    if self._model and self.cleanLoad > self.STAGE_BUDGET:
      self._fallBack("The processor has no time for {model}: using {spare}")

    self._measureChain()

    if self._denoiser is None:
      self._denoiser = self._lightDenoiser

    if self._denoiser is None:
      self._notify("Noise suppression unavailable: install pyrnnoise")

  def _loadModel(self, modelPath):
    if modelPath is None:
      return None

    try:
      model = DpdfnetDenoiser(modelPath)
      self.cleanLoad = self._measure(model.process)
      model.reset()

      return model
    except Exception as e:
      self._notify("{model} did not load: using {spare}")
      exception(e)

    return None

  def _measure(self, process):
    # measured before the first word, so a slow machine is never heard struggling
    silence = np.zeros(self._blockSize, dtype = np.float32)
    costs = []

    for _ in range(self.WARMUP_BLOCKS):
      startTime = time.perf_counter()
      process(silence)
      costs.append(time.perf_counter() - startTime)

    # the fastest quarter shows what the cpu can do, the rest is slowed down by other programs
    return float(np.percentile(costs, 25)) / self._blockSeconds

  def _measureChain(self):
    self.shapeLoad = self._measure(self.chain.process)
    # the reset builds the highs anew, so they are switched off only after it
    self.chain.reset()

    if self.shapeLoad > self.STAGE_BUDGET:
      self._dropAir()

  @property
  def denoiserName(self):
    return self._denoiser.NAME if self._denoiser else "off"

  @property
  def load(self):
    return self.cleanLoad + self.shapeLoad

  @property
  def _isNeural(self):
    return self._denoiser is not None and self._denoiser is self._model

  @property
  def delaySamples(self):
    return (self._denoiser.DELAY_SAMPLES if self._denoiser else 0) + self.chain.delaySamples

  def process(self, block):
    # both stages at once, for a run without threads
    return self.shape(self.clean(block))

  # the first stage ----------------------------------------------------------- #
  def clean(self, block):
    startTime = time.perf_counter()
    output = self._denoise(self.chain.prepare(block))
    cost = (time.perf_counter() - startTime) / self._blockSeconds

    # averaged over a second, so a single hiccup does not count
    self.cleanLoad += 0.01 * (cost - self.cleanLoad)
    self._modelReturn.hasFailed(cost)

    return output

  def _denoise(self, block):
    if self._denoiser is None:
      return block

    try:
      clean = self._denoiser.process(block)
    except Exception as e:
      # one failure must not end a live call
      exception(e)
      self._fallBack("{model} failed: {spare} took over")
      self._model = None

      return np.zeros_like(block)

    if self._model and not self._isNeural:
      return self._tryModel(block, clean)

    if self.cleanLoad > self.RUNNING_BUDGET and self._isNeural:
      self._fallBack("The processor is busy: {spare} took over from {model}")

      if self._denoiser:
        return self._crossfade(clean, self._denoiser.process(block))

    return clean

  def _tryModel(self, block, clean):
    # the model runs unheard until it proves to be in time, meanwhile it gets used to the voice
    if self._modelReturn.isResting():
      return clean

    try:
      if not self._modelReturn.isTrying:
        self._model.reset()

      modelClean = self._model.process(block)
    except Exception as e:
      exception(e)
      self._model = None

      return clean

    if not self._modelReturn.countTrial():
      return clean

    if self.cleanLoad > self.STAGE_BUDGET:
      self._modelReturn.postpone()

      return clean

    self._denoiser = self._model
    self._notify("The processor is free again: {model} is back")

    return self._crossfade(clean, modelClean)

  @staticmethod
  def _crossfade(previous, following):
    ramp = np.linspace(0.0, 1.0, len(previous), dtype = np.float32)

    return previous * (1.0 - ramp) + following * ramp

  def _fallBack(self, reason):
    if not self._isNeural:
      return

    self._denoiser = self._lightDenoiser
    self.cleanLoad = 0.0
    self._modelReturn.postpone()
    self._notify(reason)

  def reduceCleanLoad(self):
    if self._modelReturn.isTrying:
      self._modelReturn.postpone()
    else:
      self._fallBack("The processor is busy: {spare} took over from {model}")

  # the second stage ---------------------------------------------------------- #
  def shape(self, block):
    air = self.chain.air

    if air and not air.isAffordable:
      air.isAffordable = not self._airReturn.isResting()

    startTime = time.perf_counter()
    output = self.chain.process(block)
    cost = (time.perf_counter() - startTime) / self._blockSeconds
    self.shapeLoad += 0.01 * (cost - self.shapeLoad)

    if air and air.isAffordable:
      self._watchAir(air, cost)

    return output

  def _watchAir(self, air, cost):
    if air.isAudible:
      if self.shapeLoad > self.RUNNING_BUDGET:
        self._dropAir()

      return

    # the same trial as for the model: the highs are computed but not heard
    if self._airReturn.countTrial():
      if self.shapeLoad > self.STAGE_BUDGET:
        self._airReturn.postpone()
        air.isAffordable = False
      else:
        air.isAudible = True
        self._notify("The processor is free again: restored highs are back")
    elif self._airReturn.hasFailed(cost):
      air.isAffordable = False

  def _dropAir(self):
    air = self.chain.air

    if not (air and air.isAudible):
      return

    air.isAffordable = air.isAudible = False
    self.shapeLoad = 0.0
    self._airReturn.postpone()
    self._notify("The processor is busy: restored highs are off")

  def reduceShapeLoad(self):
    if self._airReturn.isTrying:
      self._airReturn.postpone()
      self.chain.air.isAffordable = False
    else:
      self._dropAir()

  # --------------------------------------------------------------------------- #
  @staticmethod
  def _notify(text):
    notice(tr(text, model = DpdfnetDenoiser.NAME, spare = RnnoiseDenoiser.NAME))

  def close(self):
    if self._lightDenoiser:
      self._lightDenoiser.close()

    self._denoiser = None
    self._lightDenoiser = None
    self._model = None
# ---------------------------------------------------------------------------- #