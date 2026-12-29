# ---------------------------------------------------------------------------- #
# DESCRIPTION: system-wide shortcut through the win32 RegisterHotKey api
# ---------------------------------------------------------------------------- #

# DEPENDENCIES --------------------------------------------------------------- #
from ctypes import WinDLL, wintypes, get_last_error

from PyQt5.QtCore import QAbstractNativeEventFilter

from modules.language import tr
# ---------------------------------------------------------------------------- #

# LOGIC ---------------------------------------------------------------------- #
# use_last_error keeps the error of our own call, plain GetLastError may return an older one
USER32 = WinDLL("user32", use_last_error = True)

WM_HOTKEY = 0x0312
ERROR_HOTKEY_ALREADY_REGISTERED = 1409

MODIFIERS = {"alt": 0x0001, "ctrl": 0x0002, "control": 0x0002, "shift": 0x0004, "win": 0x0008}
# without it a held key repeats the message and the mute flaps
MOD_NOREPEAT = 0x4000

def _parseHotkey(combo):
  # turns "ctrl+alt+m" into modifiers and a key code. accepts letters, digits and F1-F24, the rest depends on the layout
  parts = [part.strip().lower() for part in (combo or "").split("+") if part.strip()]

  if len(parts) < 2:
    return None

  *modifierNames, key = parts
  modifiers = 0

  for name in modifierNames:
    if name not in MODIFIERS:
      return None

    modifiers |= MODIFIERS[name]

  # a cyrillic letter counts as a letter too, but it has no key code
  if not key.isascii():
    return None

  if len(key) == 1 and key.isalnum():
    return modifiers | MOD_NOREPEAT, ord(key.upper())

  if key.startswith("f") and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
    return modifiers | MOD_NOREPEAT, 0x70 + int(key[1:]) - 1

  return None

def keyName(virtualKey):
  # a key code is the same in every layout, while the character is not
  if 0x30 <= virtualKey <= 0x39 or 0x41 <= virtualKey <= 0x5A:
    return chr(virtualKey).lower()

  return f"f{virtualKey - 0x6F}" if 0x70 <= virtualKey <= 0x87 else ""

class GlobalHotkey(QAbstractNativeEventFilter):
  # uses RegisterHotKey, because antivirus programs take a keyboard hook for a keylogger. windows
  # does not deliver it while an elevated window is in front
  HOTKEY_ID = 1

  def __init__(self, callback):
    super().__init__()

    self._callback = callback
    self.isRegistered = False
    self.isTaken = False

  def register(self, combo):
    # returns an empty string, or the reason when windows refuses
    self.isTaken = False
    parsed = _parseHotkey(combo)

    if not parsed:
      return self._refuse("\"{combo}\" is not a usable shortcut (expected something like ctrl+alt+m)", combo = combo)

    modifiers, virtualKey = parsed

    # without a window the message goes to the thread qt already listens to
    if USER32.RegisterHotKey(wintypes.HWND(0), self.HOTKEY_ID, modifiers, virtualKey):
      self.isRegistered = True

      return ""

    error = get_last_error()

    # only this error means a conflict, any other one has a different reason
    if error == ERROR_HOTKEY_ALREADY_REGISTERED:
      self.isTaken = True

      return self._refuse("\"{combo}\" is already taken by another program", combo = combo)

    return self._refuse("windows refused \"{combo}\" (error {error})", combo = combo, error = error)

  @staticmethod
  def _refuse(problem, **values):
    return tr(problem, **values)

  def unregister(self):
    if not self.isRegistered:
      return

    USER32.UnregisterHotKey(wintypes.HWND(0), self.HOTKEY_ID)
    self.isRegistered = False

  def nativeEventFilter(self, eventType, message):
    # every windows message passes through here, so it stays short. this is the ui thread, widgets are safe
    if eventType == b"windows_generic_MSG":
      msg = wintypes.MSG.from_address(int(message))

      if msg.message == WM_HOTKEY and msg.wParam == self.HOTKEY_ID:
        self._callback()

    return False, 0
# ---------------------------------------------------------------------------- #