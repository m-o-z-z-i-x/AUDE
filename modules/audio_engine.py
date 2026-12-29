# ---------------------------------------------------------------------------- #
# DESCRIPTION: realtime microphone to virtual audio device engine
# ---------------------------------------------------------------------------- #

# DEPENDENCIES --------------------------------------------------------------- #
import queue
import sys
import threading
import time

from collections import deque
from ctypes import WinDLL, byref, c_ulong, c_void_p
from dataclasses import dataclass

import numpy as np
import sounddevice as sd

from modules.journal import exception
from modules.voice_pipeline import VoicePipeline
# ---------------------------------------------------------------------------- #

# LOGIC ---------------------------------------------------------------------- #
# the window and the sound share the lock of python. by default the sound waits up to 5 ms for a frame being drawn,
# half of its block
sys.setswitchinterval(0.0005)

@dataclass
class EngineStats:
  latencyMs: float = 0.0
  load: float = 0.0
  denoiser: str = ""
  isMuted: bool = False
  isSpeech: bool = False

class AudioEngine:
  # the callbacks only move blocks between queues, two workers do the processing, one per stage of the pipeline.
  # the queue covers a late worker, but a late callback is a dropout
  PRIME_BLOCKS = 3
  DRIFT_WATERMARK = 6
  DRIFT_BLOCKS = 100
  BACKLOG_LIMIT = 8
  BACKLOG_STRIKES = 3
  # rare hiccups over a long call are not an overload
  STRIKE_SECONDS = 10.0
  SPECTRUM_SAMPLES = 1024

  def __init__(
    self,
    inputDevice = None,
    outputDevice = None,
    sampleRate = 48000,
    blockSize = 480,
    outputChannels = 1,
    pipeline = None
  ):
    self._inputDevice = inputDevice
    self._outputDevice = outputDevice
    self._sampleRate = sampleRate
    self._blockSize = blockSize
    self._outputChannels = max(1, outputChannels)
    self.pipeline = pipeline or VoicePipeline(sampleRate, blockSize)
    self._stats = EngineStats()

    self._inputStream = None
    self._outputStream = None
    self._workers = []
    self._isRunning = False
    self._inputQueue = queue.Queue(maxsize = 32)
    self._cleanQueue = queue.Queue(maxsize = 32)
    self._outputQueue = queue.Queue(maxsize = 64)
    self._highestPeak = 0.0

    self._driftCount = 0
    self._isPriming = True
    self._isFadingIn = True
    self._muteGain = 1.0
    self._lastSample = 0.0

    # newest output for the spectrum. replaced as a whole, so the ui thread needs no lock
    self._spectrumSamples = np.zeros(self.SPECTRUM_SAMPLES, dtype = np.float32)

  def configureEffects(self, **switches):
    self.pipeline.chain.updateSettings(**switches)

  def start(self):
    if self._isRunning:
      return

    self._stats = EngineStats()
    self._isRunning = True
    self._workers = [
      threading.Thread(target = self._workerLoop, args = stage, daemon = True) for stage in (
        (self._inputQueue, self._clean, self._cleanQueue, self.pipeline.reduceCleanLoad),
        (self._cleanQueue, self.pipeline.shape, self._outputQueue, self.pipeline.reduceShapeLoad)
      )
    ]

    for worker in self._workers:
      worker.start()

    try:
      self._inputStream = sd.InputStream(
        samplerate = self._sampleRate,
        blocksize = self._blockSize,
        device = self._inputDevice,
        channels = 1,
        dtype = "float32",
        callback = self._inputCallback
      )

      self._outputStream = sd.OutputStream(
        samplerate = self._sampleRate,
        blocksize = self._blockSize,
        device = self._outputDevice,
        channels = self._outputChannels,
        dtype = "float32",
        callback = self._outputCallback
      )

      self._inputStream.start()
      self._outputStream.start()
    except Exception:
      # a failed output must not leave the microphone open
      self.stop()

      raise

  def stop(self):
    self._isRunning = False

    for stream in filter(None, (self._inputStream, self._outputStream)):
      try:
        stream.stop()
        stream.close()
      except Exception as e:
        exception(e)

    self._inputStream = None
    self._outputStream = None

    if self._workers:
      for worker in self._workers:
        worker.join(timeout = 2.0)

      # the native state may be freed only after the threads have left it
      if not any(worker.is_alive() for worker in self._workers):
        self.pipeline.close()

      self._workers = []

  def setMuted(self, isMuted):
    self._stats.isMuted = isMuted

  def getSpectrumSamples(self):
    return self._spectrumSamples

  def takeInputPeak(self):
    # the window looks once per several blocks and would miss a short overload
    peak, self._highestPeak = self._highestPeak, 0.0

    return peak

  def getStats(self):
    # own delay plus the blocks waiting in the queues and one block of the device
    waiting = self._inputQueue.qsize() + self._cleanQueue.qsize() + self._outputQueue.qsize() + 1
    self._stats.latencyMs = (self.pipeline.delaySamples + waiting * self._blockSize) * 1000.0 / self._sampleRate
    self._stats.load = self.pipeline.load
    self._stats.denoiser = self.pipeline.denoiserName
    self._stats.isSpeech = self.pipeline.chain.isSpeaking

    return self._stats

  def _inputCallback(self, indata, frames, callbackTime, status):
    try:
      self._inputQueue.put_nowait(indata[:, 0].copy())
    except queue.Full:
      pass

  def _clean(self, block):
    self._highestPeak = max(self._highestPeak, float(np.max(np.abs(block))))

    return self.pipeline.clean(block)

  def _workerLoop(self, source, process, target, reduceLoad):
    releasePriority = self._raisePriority()
    strikes = deque(maxlen = self.BACKLOG_STRIKES)

    try:
      while self._isRunning:
        try:
          block = source.get(timeout = 0.2)
        except queue.Empty:
          continue

        self._dropBacklog(source, strikes, reduceLoad)

        try:
          processed = process(block)
        except Exception as e:
          exception(e)
          processed = np.zeros(self._blockSize, dtype = np.float32)

        try:
          target.put_nowait(processed)
        except queue.Full:
          pass
    finally:
      releasePriority()

  def _dropBacklog(self, source, strikes, reduceLoad):
    # old audio is useless in a call, so it is dropped. when that repeats, this stage needs lighter processing
    if source.qsize() < self.BACKLOG_LIMIT:
      return

    now = time.monotonic()
    strikes.append(now)

    while source.qsize() > 1:
      try:
        source.get_nowait()
      except queue.Empty:
        break

    if len(strikes) == self.BACKLOG_STRIKES and now - strikes[0] < self.STRIKE_SECONDS:
      strikes.clear()
      reduceLoad()

  @staticmethod
  def _raisePriority():
    # windows has a priority class for audio, it keeps busy programs from starving this thread
    try:
      avrt = WinDLL("avrt")
      avrt.AvSetMmThreadCharacteristicsW.restype = c_void_p
      avrt.AvRevertMmThreadCharacteristics.argtypes = [c_void_p]
      handle = avrt.AvSetMmThreadCharacteristicsW("Pro Audio", byref(c_ulong(0)))

      return lambda: avrt.AvRevertMmThreadCharacteristics(handle) if handle else None
    except Exception:
      return lambda: None

  def _nextBlock(self):
    # after a gap wait for a few blocks, otherwise the queue runs dry again at once
    if self._isPriming:
      if self._outputQueue.qsize() < self.PRIME_BLOCKS:
        return None

      self._isPriming = False
      self._isFadingIn = True

    try:
      return self._outputQueue.get_nowait()
    except queue.Empty:
      self._isPriming = True

      return None

  def _outputCallback(self, outdata, frames, callbackTime, status):
    block = self._nextBlock()

    if block is None:
      # fade out the last sample, a cut to zero would click
      block = self._lastSample * np.exp(-np.arange(frames, dtype = np.float32) / 48.0)
    else:
      block = self._guardDrift(block)

      if self._isFadingIn:
        block = block * np.linspace(0.0, 1.0, len(block), dtype = np.float32)
        self._isFadingIn = False

      if len(block) != frames:
        block = np.pad(block[:frames], (0, max(0, frames - len(block))))

    # muted here at the very end, so it also silences the queued blocks
    muteTarget = 0.0 if self._stats.isMuted else 1.0

    if self._muteGain != 1.0 or muteTarget != 1.0:
      block = block * np.linspace(self._muteGain, muteTarget, frames, dtype = np.float32)
      self._muteGain = muteTarget

    self._lastSample = float(block[-1])

    # the spectrum shows what actually leaves the program
    self._spectrumSamples = np.concatenate([self._spectrumSamples[frames:], block])[-self.SPECTRUM_SAMPLES:]
    outdata[:] = block.reshape(-1, 1)

  def _guardDrift(self, block):
    # the microphone clock may run faster and slowly fill the queue. after a second above the limit
    # two blocks merge into one
    if self._outputQueue.qsize() <= self.DRIFT_WATERMARK:
      self._driftCount = 0

      return block

    self._driftCount += 1

    if self._driftCount < self.DRIFT_BLOCKS:
      return block

    self._driftCount = 0

    try:
      extra = self._outputQueue.get_nowait()
    except queue.Empty:
      return block

    ramp = np.linspace(0.0, 1.0, len(block), dtype = np.float32)

    return block * (1.0 - ramp) + extra * ramp
# ---------------------------------------------------------------------------- #