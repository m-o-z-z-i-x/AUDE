# ---------------------------------------------------------------------------- #
# DESCRIPTION: spectrum strip with an idle wave and live output
# ---------------------------------------------------------------------------- #

# DEPENDENCIES --------------------------------------------------------------- #
import numpy as np

from PyQt5 import QtCore, QtGui, QtWidgets
# ---------------------------------------------------------------------------- #

# LOGIC ---------------------------------------------------------------------- #
class SpectrumWidget(QtWidgets.QWidget):
  # both modes share the same bars and differ only in where the values come from
  BAR_WIDTH = 4
  BAR_GAP = 2
  # bars never fall to zero, a strip with holes looks broken
  BAR_FLOOR = 0.12
  FRAME_MS = 40
  FFT_SIZE = 1024

  IDLE = QtGui.QColor("#464646")
  LIVE = QtGui.QColor("#e0a458")

  def __init__(self, parent = None):
    super().__init__(parent)

    self._idlePhase = 0.0
    self._source = None
    self._window = np.hamming(self.FFT_SIZE)
    self._frameTimer = QtCore.QTimer(self)

    self._frameTimer.timeout.connect(self._tick)
    self._frameTimer.start(self.FRAME_MS)

  def setSource(self, source):
    # source returns the newest output samples, None shows the gray wave. the widget asks at its own
    # rate, a repaint per block is too expensive
    self._source = source

  def _tick(self):
    # the wave moves in both modes, so starting and stopping does not jump
    self._idlePhase += 0.0008 * self.FRAME_MS
    self.update()

  def _barLayout(self, width):
    # bars fill the whole width, spare pixels go to the sides
    barCount = (width + self.BAR_GAP) // (self.BAR_WIDTH + self.BAR_GAP)
    usedWidth = barCount * self.BAR_WIDTH + (barCount - 1) * self.BAR_GAP

    return barCount, (width - usedWidth) // 2

  def _idleBarValues(self, barCount):
    # a few sine waves of different width drift at different speeds
    t = self._idlePhase
    norm = np.linspace(0, 1, barCount)

    return (
      0.15 * np.abs(np.sin(np.pi * (norm * 2.0 + t * 0.25))) +
      0.10 * np.abs(np.sin(np.pi * (norm * 4.5 + t * 0.40))) +
      0.06 * np.abs(np.sin(np.pi * (norm * 8.0 + t * 0.55))) +
      0.03 * np.abs(np.sin(np.pi * (norm * 15.0 + t * 0.70)))
    )

  def _liveBarValues(self, barCount):
    audioChunk = self._source()[-self.FFT_SIZE:]

    # the range from -80 to 0 dB becomes 0..1. dividing by the window puts a full-scale sine at 0 dB
    magnitude = np.abs(np.fft.rfft(audioChunk * self._window)) * 2.0 / self._window.sum()
    magnitudeDb = (np.clip(20 * np.log10(np.maximum(magnitude, 1e-10)), -80, 0) + 80) / 80

    # logarithmic edges, because this is how we hear pitch. repeated low edges keep the bar count
    minBin = max(1, int(self.FFT_SIZE * 0.006))
    maxBin = min(len(magnitudeDb) - 1, int(self.FFT_SIZE * 0.45))
    edges = np.round(np.logspace(np.log10(minBin), np.log10(maxBin), barCount + 1)).astype(int)
    edges = np.maximum.accumulate(edges)

    # the peak of every range, an empty one takes its first bin
    return np.array([
      np.max(magnitudeDb[start:max(start + 1, stop)]) for start, stop in zip(edges, edges[1:])
    ])

  def _shapeBarValues(self, barValues):
    # smoothing over three bars, the padding keeps the outer ones from sinking
    if len(barValues) > 2:
      barValues = np.convolve(np.pad(barValues, 1, mode = "edge"), np.ones(3) / 3, mode = "valid")

    return self.BAR_FLOOR + (1.0 - self.BAR_FLOOR) * np.clip(barValues, 0.0, 1.0)

  def paintEvent(self, _):
    painter = QtGui.QPainter(self)

    width = self.width()
    height = self.height()
    barCount, left = self._barLayout(width)
    barValues = self._idleBarValues(barCount)

    # speech rises out of the same wave, so silence looks like the idle strip
    if self._source is not None:
      barValues = np.maximum(self._liveBarValues(barCount), barValues)

    barValues = self._shapeBarValues(barValues)

    color = self.IDLE if self._source is None else self.LIVE

    for value in barValues:
      barHeight = max(3, int(value * height))
      painter.fillRect(left, height - barHeight, self.BAR_WIDTH, barHeight, color)
      left += self.BAR_WIDTH + self.BAR_GAP
# ---------------------------------------------------------------------------- #