# ---------------------------------------------------------------------------- #
# DESCRIPTION: speech detection on the level of the already denoised signal
# ---------------------------------------------------------------------------- #

# LOGIC ---------------------------------------------------------------------- #
class SpeechDetector:
  # after the denoiser whatever is still loud is speech, so no extra network is needed. levels are
  # relative to the talker, a quiet microphone works too
  RANGE_DB = 40.0
  HYSTERESIS_DB = 6.0
  FLOOR_MARGIN_DB = 10.0
  ABSOLUTE_FLOOR_DB = -78.0
  PEAK_START_DB = -48.0
  PEAK_DECAY_DB = 1.0

  def __init__(self, blockMs = 10.0):
    self._blockSeconds = blockMs / 1000.0
    self.reset()

  def reset(self):
    self.isSpeech = False
    self.silenceMs = 1e9
    self.peakDb = self.PEAK_START_DB
    self._floorDb = -120.0

  def update(self, levelDb):
    # follows the talker quickly and forgets slowly, so one shout does not make it deaf. it never
    # sinks below its start, or noise would pass as speech
    if levelDb > self.peakDb:
      self.peakDb += 0.3 * (levelDb - self.peakDb)
    else:
      self.peakDb = max(self.PEAK_START_DB, self.peakDb - self.PEAK_DECAY_DB * self._blockSeconds)

    # follows the quietest level: drops at once, climbs 3 dB per second
    self._floorDb = max(-120.0, min(levelDb, self._floorDb + 3.0 * self._blockSeconds))

    threshold = max(self.ABSOLUTE_FLOOR_DB, self.peakDb - self.RANGE_DB, self._floorDb + self.FLOOR_MARGIN_DB)
    self.isSpeech = levelDb > threshold - (self.HYSTERESIS_DB if self.isSpeech else 0.0)
    self.silenceMs = 0.0 if self.isSpeech else self.silenceMs + self._blockSeconds * 1000.0

    return self.isSpeech
# ---------------------------------------------------------------------------- #