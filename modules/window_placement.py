# ---------------------------------------------------------------------------- #
# DESCRIPTION: puts the window in the center of the screen
# ---------------------------------------------------------------------------- #

# DEPENDENCIES --------------------------------------------------------------- #
from PyQt5 import QtGui, QtWidgets
# ---------------------------------------------------------------------------- #

# LOGIC ---------------------------------------------------------------------- #
def centerWindow(window):
  # the screen with the cursor is the one the user looks at. between two screens there may be none
  screen = QtWidgets.QApplication.screenAt(QtGui.QCursor.pos()) or QtWidgets.QApplication.primaryScreen()

  # a hidden window reports its size without the title bar, so the margins are asked for separately
  window.winId()
  frame = window.geometry().marginsAdded(window.windowHandle().frameMargins())
  area = screen.availableGeometry()
  frame.moveCenter(area.center())

  # on a low screen the title bar matters more than the center
  frame.moveTop(max(frame.top(), area.top()))
  window.move(frame.topLeft())
# ---------------------------------------------------------------------------- #