# ---------------------------------------------------------------------------- #
# DESCRIPTION: buttons, tabs and switches with their own painting, shortcut capture
# ---------------------------------------------------------------------------- #

# DEPENDENCIES --------------------------------------------------------------- #
from PyQt5 import QtCore, QtGui, QtWidgets

from modules.global_hotkey import keyName
from modules.language import tr
# ---------------------------------------------------------------------------- #

# LOGIC ---------------------------------------------------------------------- #
class IconButton(QtWidgets.QPushButton):
  def paintEvent(self, _):
    # qt draws icons without smoothing, and thin lines turn ragged at a scale like 1.2
    painter = QtWidgets.QStylePainter(self)
    painter.setRenderHint(QtGui.QPainter.SmoothPixmapTransform)

    option = QtWidgets.QStyleOptionButton()
    self.initStyleOption(option)
    painter.drawControl(QtWidgets.QStyle.CE_PushButton, option)

class TabButton(QtWidgets.QToolButton):
  ACCENT = QtGui.QColor("#e0a458")
  DOT_SIZE = 6

  def __init__(self, parent = None):
    super().__init__(parent)

    self._hasNews = False

  def setNews(self, hasNews):
    # a dot at the icon marks a page with something unread
    self._hasNews = hasNews
    self.update()

  def paintEvent(self, _):
    painter = QtWidgets.QStylePainter(self)
    painter.setRenderHints(QtGui.QPainter.SmoothPixmapTransform | QtGui.QPainter.Antialiasing)

    option = QtWidgets.QStyleOptionToolButton()
    self.initStyleOption(option)
    painter.drawComplexControl(QtWidgets.QStyle.CC_ToolButton, option)

    if self._hasNews:
      painter.setPen(QtCore.Qt.NoPen)
      painter.setBrush(self.ACCENT)
      painter.drawEllipse(self.width() // 2 + self.iconSize().width() // 2, 6, self.DOT_SIZE, self.DOT_SIZE)

class HotkeyButton(QtWidgets.QPushButton):
  # click it and press the keys. an empty string means the user changed their mind
  captureStarted = QtCore.pyqtSignal()
  capturing = QtCore.pyqtSignal(str)
  captureFinished = QtCore.pyqtSignal(str)

  MODIFIERS = (
    (QtCore.Qt.ControlModifier, "ctrl"),
    (QtCore.Qt.AltModifier, "alt"),
    (QtCore.Qt.ShiftModifier, "shift"),
    (QtCore.Qt.MetaModifier, "win")
  )

  def __init__(self, parent = None):
    super().__init__(parent)

    self.clicked.connect(self._onClicked)

  @staticmethod
  def caption(combo):
    return "+".join(part.strip().capitalize() for part in combo.split("+"))

  def _onClicked(self):
    if not self.isChecked():
      self._finish("")

      return

    self.setText(tr("Press the keys"))
    self.setFocus()
    self.captureStarted.emit()

  def _finish(self, combo):
    # unchecked first, otherwise losing the focus would finish it twice
    self.setChecked(False)
    self.clearFocus()
    self.captureFinished.emit(combo)

  def _heldModifiers(self, event):
    return [name for modifier, name in self.MODIFIERS if event.modifiers() & modifier]

  def keyPressEvent(self, event):
    if not self.isChecked():
      return

    if event.key() == QtCore.Qt.Key_Escape:
      self._finish("")

      return

    held = self._heldModifiers(event)
    key = keyName(event.nativeVirtualKey())

    if not held and event.key() in (QtCore.Qt.Key_Delete, QtCore.Qt.Key_Backspace):
      self._finish("off")
    elif not key:
      self.setText(self.caption("+".join([*held, "…"])) if held else tr("Press the keys"))
    elif held in ([], ["shift"]) or held == ["alt"] and key == "f4":
      # a letter alone or with shift would be taken away from typing everywhere
      self.capturing.emit(tr("Add Ctrl or Alt"))
    else:
      self._finish("+".join([*held, key]))

  def keyReleaseEvent(self, event):
    if self.isChecked() and not self._heldModifiers(event):
      self.setText(tr("Press the keys"))

  def focusOutEvent(self, event):
    super().focusOutEvent(event)

    if self.isChecked():
      self._finish("")

class SwitchRow(QtWidgets.QCheckBox):
  # the first line of the text is the name, the second explains what the switch does
  TEXT_LEFT = 34
  DESCRIPTION_PIXELS = 12

  TITLE_ON = QtGui.QColor("#dedede")
  TITLE_OFF = QtGui.QColor("#a0a0a0")
  DESCRIPTION_ON = QtGui.QColor("#a0a0a0")
  DESCRIPTION_OFF = QtGui.QColor("#808080")

  def paintEvent(self, _):
    option = QtWidgets.QStyleOptionButton()
    self.initStyleOption(option)
    option.text = ""

    painter = QtWidgets.QStylePainter(self)
    painter.drawControl(QtWidgets.QStyle.CE_CheckBox, option)

    title, _, description = self.text().partition("\n")
    font = QtGui.QFont(self.font())
    font.setPixelSize(self.DESCRIPTION_PIXELS)
    font.setWeight(QtGui.QFont.Normal)

    # both lines are centered together, whatever the height of the row
    titleHeight = self.fontMetrics().height()
    descriptionHeight = QtGui.QFontMetrics(font).height()
    top = (self.height() - titleHeight - descriptionHeight) // 2
    width = self.width() - self.TEXT_LEFT

    painter.setPen(self.TITLE_ON if self.isChecked() else self.TITLE_OFF)
    titleArea = QtCore.QRect(self.TEXT_LEFT, top, width, titleHeight)
    painter.drawText(titleArea, QtCore.Qt.AlignVCenter, title)
    painter.setFont(font)
    painter.setPen(self.DESCRIPTION_ON if self.isChecked() else self.DESCRIPTION_OFF)
    descriptionArea = QtCore.QRect(self.TEXT_LEFT, top + titleHeight, width, descriptionHeight)
    painter.drawText(descriptionArea, QtCore.Qt.AlignVCenter, description)
# ---------------------------------------------------------------------------- #