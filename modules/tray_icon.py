# ---------------------------------------------------------------------------- #
# DESCRIPTION: tray icon that keeps the program running without its window
# ---------------------------------------------------------------------------- #

# DEPENDENCIES --------------------------------------------------------------- #
from PyQt5 import QtCore, QtGui, QtWidgets

from modules.language import tr
from modules.metadata import APP_NAME
from modules.window_placement import centerWindow
# ---------------------------------------------------------------------------- #

# LOGIC ---------------------------------------------------------------------- #
class TrayIcon(QtWidgets.QSystemTrayIcon):
  # the window is really closed, not hidden
  windowClosed = QtCore.pyqtSignal()
  windowHidden = QtCore.pyqtSignal()

  def __init__(self, window, menuParent):
    super().__init__(window)

    self.closesToTray = True
    self.minimizesToTray = True
    self._window = window

    # child of a styled widget, so the menu gets the colors of ui/gui.ui
    self._menu = QtWidgets.QMenu(menuParent)
    self._openAction = self._menu.addAction("")
    self._menu.addSeparator()
    self.startStopAction = self._menu.addAction("")
    self.muteAction = self._menu.addAction("")
    self._menu.addSeparator()
    self.quitAction = self._menu.addAction("")

    self._openAction.triggered.connect(self._showWindow)
    self.activated.connect(self._onActivated)
    self.setContextMenu(self._menu)
    window.installEventFilter(self)

  def setState(self, state, stateName):
    # the icon shows whether others can hear the user
    isRunning = state != "off"

    self.setIcon(QtGui.QIcon(f":/icons/icons/tray_{state}.png"))
    self.setToolTip(f"{APP_NAME} — {stateName}")
    self._openAction.setText(tr("Open {name}", name = APP_NAME))
    self.startStopAction.setText(tr("Stop") if isRunning else tr("Start"))
    self.muteAction.setText(tr("Unmute") if state == "muted" else tr("Mute"))
    self.quitAction.setText(tr("Quit"))
    self.muteAction.setEnabled(isRunning)

  def _showWindow(self):
    # an open window stays where the user has put it
    if not self._window.isVisible():
      centerWindow(self._window)

    self._window.showNormal()
    self._window.raise_()
    self._window.activateWindow()

  def eventFilter(self, watched, event):
    if event.type() == QtCore.QEvent.Close:
      # windows closes every window on shutdown, refusing would block it
      if self.closesToTray and self._isUsable() and not QtWidgets.QApplication.instance().isSavingSession():
        event.ignore()
        self._hideWindow()

        return True

      self.windowClosed.emit()
    elif event.type() == QtCore.QEvent.WindowStateChange:
      if self._window.isMinimized() and self.minimizesToTray and self._isUsable():
        # hiding right here leaves an empty taskbar button
        QtCore.QTimer.singleShot(0, self._hideWindow)

    return super().eventFilter(watched, event)

  def _isUsable(self):
    # without a tray a hidden window could never come back
    return self.isVisible() and self.isSystemTrayAvailable()

  def _hideWindow(self):
    self._window.hide()
    self.windowHidden.emit()

  def _onActivated(self, reason):
    if reason in (self.Trigger, self.DoubleClick):
      self._showWindow()
# ---------------------------------------------------------------------------- #