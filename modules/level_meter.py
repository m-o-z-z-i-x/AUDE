# ---------------------------------------------------------------------------- #
# DESCRIPTION: microphone level strip under the microphone picker
# ---------------------------------------------------------------------------- #

# DEPENDENCIES --------------------------------------------------------------- #
from math import log10

from PyQt5 import QtCore, QtGui, QtWidgets
# ---------------------------------------------------------------------------- #

# LOGIC ---------------------------------------------------------------------- #
class LevelMeter(QtWidgets.QWidget):
  # fits the width of the strip, so the last segment meets the edge
  SEGMENT_WIDTH = 8
  SEGMENT_GAP = 2
  FRAME_MS = 40

  FLOOR_DB = -60.0
  FALL_DB = 2.0
  # an overloaded microphone cuts peaks at full scale. the warning stays longer, since a peak is too short to notice
  CLIP_PEAK = 0.98
  CLIP_FRAMES = 40
  CLIP_SEGMENTS = 4

  EMPTY = QtGui.QColor("#3a3a3a")
  ACCENT = QtGui.QColor("#e0a458")
  CLIP = QtGui.QColor("#d9534f")

  def __init__(self, parent = None):
    super().__init__(parent)

    self._source = None
    self._levelDb = self.FLOOR_DB
    self._clipFrames = 0
    self._frameTimer = QtCore.QTimer(self)

    self._frameTimer.timeout.connect(self._tick)
    self._frameTimer.start(self.FRAME_MS)

  def setSource(self, source):
    # source returns the highest peak since its last call, None stops the meter
    self._source = source

    if source is None:
      self._levelDb = self.FLOOR_DB
      self._clipFrames = 0
      self.update()

  def _tick(self):
    if self._source is None:
      return

    peak = self._source()
    levelDb = 20.0 * log10(max(peak, 1e-6))

    # up at once, down slowly, otherwise the strip flickers
    self._levelDb = max(levelDb, self._levelDb - self.FALL_DB, self.FLOOR_DB)
    self._clipFrames = self.CLIP_FRAMES if peak >= self.CLIP_PEAK else max(0, self._clipFrames - 1)
    self.update()

  def paintEvent(self, _):
    painter = QtGui.QPainter(self)
    step = self.SEGMENT_WIDTH + self.SEGMENT_GAP
    count = (self.width() + self.SEGMENT_GAP) // step
    lit = round(count * min(1.0, 1.0 - self._levelDb / self.FLOOR_DB))

    for i in range(count):
      isClipped = self._clipFrames and i >= count - self.CLIP_SEGMENTS
      color = self.CLIP if isClipped else self.ACCENT if i < lit else self.EMPTY
      painter.fillRect(i * step, 0, self.SEGMENT_WIDTH, self.height(), color)
# ---------------------------------------------------------------------------- #