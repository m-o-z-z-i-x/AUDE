# ---------------------------------------------------------------------------- #
# DESCRIPTION: starts the program together with windows
# ---------------------------------------------------------------------------- #

# DEPENDENCIES --------------------------------------------------------------- #
import sys
import winreg

from pathlib import Path
from subprocess import list2cmdline

from modules.metadata import APP_NAME
# ---------------------------------------------------------------------------- #

# LOGIC ---------------------------------------------------------------------- #
AUTOSTART_FLAG = "--autostart"
VALUE_NAME = APP_NAME

# the list of the current user, it needs no administrator rights
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
# the task manager keeps its switches here. an odd first byte means the user has turned the program off
APPROVED_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"

def _isBuilt():
  # nuitka defines this name in a built program
  return "__compiled__" in globals()

def restartArguments():
  # a restart asked for in the window must not hide it
  return [argument for argument in sys.argv[1:] if argument != AUTOSTART_FLAG]

def programCommand(arguments):
  program = Path(sys.argv[0]).resolve()

  if _isBuilt():
    return str(program), list(arguments)

  # from source python runs the script, without a console window
  windowless = Path(sys.executable).with_name("pythonw.exe")

  return str(windowless if windowless.exists() else sys.executable), [str(program), *arguments]

def _command():
  target, arguments = programCommand([AUTOSTART_FLAG])

  # quoted even without spaces, windows guesses where an unquoted path ends
  return f"\"{target}\" {list2cmdline(arguments)}"

def _read(key):
  try:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
      return winreg.QueryValueEx(handle, VALUE_NAME)[0]
  except OSError:
    return None

def _write(command):
  with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as handle:
    winreg.SetValueEx(handle, VALUE_NAME, 0, winreg.REG_SZ, command)

def _delete(key):
  try:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE) as handle:
      winreg.DeleteValue(handle, VALUE_NAME)
  except FileNotFoundError:
    pass

def isEnabled():
  approved = _read(APPROVED_KEY)

  return bool(_read(RUN_KEY)) and not (approved and approved[0] & 1)

def setEnabled(isEnabled):
  _delete(APPROVED_KEY)

  if isEnabled:
    _write(_command())
  else:
    _delete(RUN_KEY)

def refreshPath():
  # the program is a single file and may be moved. a run from source must not replace the built one
  if _isBuilt() and _read(RUN_KEY) not in (None, _command()):
    _write(_command())
# ---------------------------------------------------------------------------- #