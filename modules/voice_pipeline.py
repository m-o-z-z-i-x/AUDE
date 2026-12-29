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
class VoicePipeline:
  # share of realtime the model may take, the rest belongs to the voice chain and the call itself
  WARMUP_BUDGET = 0.6
  # the same for the model and the voice chain together. past it the restored highs go first, the denoiser matters more
  CHAIN_BUDGET = 0.8
  # up to here every block is still ready on time, a lower limit gives up quality for nothing
  RUNNING_BUDGET = 0.97
  WARMUP_BLOCKS = 30
  # the highs return after this many calm blocks. every overload doubles the wait, since flickering highs sound worse
  AIR_REST_BLOCKS = 1000
  AIR_CALM_LOAD = 0.6
  # the model returns after a silent trial next to the light denoiser. a failed trial doubles the wait as well
  MODEL_REST_BLOCKS = 1500
  TRIAL_BLOCKS = 200
  # a trial may fall behind by this many blocks, the output queue holds more
  TRIAL_LAG = 1.5
  MAX_REST_BLOCKS = 30000

  def __init__(self, sampleRate = 48000, blockSize = 480, modelPath = None, useModel = True):
    self._blockSeconds = blockSize / sampleRate
    self._blockSize = blockSize
    self.chain = VoiceChain(VoiceChainSettings(sampleRate = sampleRate, blockSize = blockSize))
    self.load = 0.0
    self._airRest = self.AIR_REST_BLOCKS
    self._modelRest = self.MODEL_REST_BLOCKS
    self._calmBlocks = self._waitBlocks = self._trialBlocks = 0
    self._trialLag = 0.0
    self._lightDenoiser = RnnoiseDenoiser() if RnnoiseDenoiser.isAvailable() else None
    self._model = self._loadModel(modelPath or findModel()) if useModel else None
    self._denoiser = self._model

    if self._model and self.load > self.WARMUP_BUDGET:
      # maybe the cpu is only busy right now, so the model gets another chance later
      self._modelRest = self.MAX_REST_BLOCKS
      self._fallBack("The processor has no time for {model}: using {spare}")

    self._dropAirIfSlow(self.CHAIN_BUDGET - (self.load if self._isNeural else 0.0))

    if self._denoiser is None:
      self._denoiser = self._lightDenoiser

    if self._denoiser is None:
      self._notify("Noise suppression unavailable: install pyrnnoise")

  def _loadModel(self, modelPath):
    if modelPath is None:
      return None

    try:
      model = DpdfnetDenoiser(modelPath)
      self.load = self._measure(model.process)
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

  def _dropAirIfSlow(self, budget):
    if not self.chain.air:
      return

    cost = self._measure(self.chain.process)
    # the reset builds the highs anew, so they are switched off only after it
    self.chain.reset()

    if cost > budget:
      self._dropAir()

  @property
  def denoiserName(self):
    return self._denoiser.NAME if self._denoiser else "off"

  @property
  def _isNeural(self):
    return self._denoiser is not None and self._denoiser is self._model

  @property
  def delaySamples(self):
    return (self._denoiser.DELAY_SAMPLES if self._denoiser else 0) + self.chain.delaySamples

  def process(self, block):
    startTime = time.perf_counter()
    output = self.chain.process(self._denoise(self.chain.prepare(block)))
    cost = (time.perf_counter() - startTime) / self._blockSeconds

    # averaged over a second, so a single hiccup does not count
    self.load += 0.01 * (cost - self.load)
    self._watchTrial(cost)
    self._restoreAir()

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

    if self.load > self.RUNNING_BUDGET and not self._dropAir() and self._isNeural:
      self._fallBack("The processor is busy: {spare} took over from {model}")

      if self._denoiser:
        return self._crossfade(clean, self._denoiser.process(block))

    return clean

  def _tryModel(self, block, clean):
    # the model runs unheard until it proves to be in time, meanwhile it gets used to the voice
    if self._waitBlocks > 0:
      self._waitBlocks -= 1

      return clean

    try:
      if self._trialBlocks == 0:
        self._trialLag = 0.0
        self._model.reset()

      modelClean = self._model.process(block)
    except Exception as e:
      exception(e)
      self._model = None

      return clean

    self._trialBlocks += 1

    if self._trialBlocks < self.TRIAL_BLOCKS:
      return clean

    self._trialBlocks = 0

    if self.load > self.CHAIN_BUDGET:
      self._postponeModel()

      return clean

    self._denoiser = self._model
    self._notify("The processor is free again: {model} is back")

    return self._crossfade(clean, modelClean)

  def _watchTrial(self, cost):
    # an average is too slow here, a trial has to end before anybody hears it
    if self._trialBlocks == 0:
      return

    self._trialLag = max(0.0, self._trialLag + cost - 1.0)

    if self._trialLag > self.TRIAL_LAG:
      self._postponeModel()

  def _postponeModel(self):
    self._trialBlocks = 0
    self._waitBlocks = self._modelRest
    self._modelRest = min(2 * self._modelRest, self.MAX_REST_BLOCKS)

  def _dropAir(self):
    if not (self.chain.air and self.chain.air.isAffordable):
      return False

    self.chain.air.isAffordable = False
    self.load = 0.0
    self._calmBlocks = 0
    self._notify("The processor is busy: restored highs are off")

    return True

  def _restoreAir(self):
    # the denoiser returns first, unless the cpu has shown that it has no time for it
    isModelNext = self._model and not self._isNeural and self._modelRest < self.MAX_REST_BLOCKS

    if not self.chain.air or self.chain.air.isAffordable or isModelNext:
      return

    self._calmBlocks = self._calmBlocks + 1 if self.load < self.AIR_CALM_LOAD else 0

    if self._calmBlocks >= self._airRest:
      self._airRest = min(2 * self._airRest, self.MAX_REST_BLOCKS)
      self.chain.air.isAffordable = True
      self._notify("The processor is free again: restored highs are back")

  def reduceLoad(self):
    # the first overload costs the highs, the next one the denoiser
    if self._trialBlocks:
      self._postponeModel()
    elif not self._dropAir() and self._isNeural:
      self._fallBack("The processor is busy: {spare} took over from {model}")

  @staticmethod
  def _crossfade(previous, following):
    ramp = np.linspace(0.0, 1.0, len(previous), dtype = np.float32)

    return previous * (1.0 - ramp) + following * ramp

  def _fallBack(self, reason):
    if not self._isNeural:
      return

    self._denoiser = self._lightDenoiser
    self.load = 0.0
    self._postponeModel()
    self._notify(reason)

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