# ---------------------------------------------------------------------------- #
# DESCRIPTION: user choices carried over between launches
# ---------------------------------------------------------------------------- #

# DEPENDENCIES --------------------------------------------------------------- #
import json

from dataclasses import dataclass, asdict, fields

from modules.journal import notice
from modules.language import tr
from modules.paths import DATA_ROOT
# ---------------------------------------------------------------------------- #

# LOGIC ---------------------------------------------------------------------- #
SETTINGS_PATH = DATA_ROOT / "settings.json"

@dataclass
class UserSettings:
  # stored by name, because indexes change with every plugged device. empty means "Auto"
  inputDevice: str = ""
  outputDevice: str = ""
  loCutEnabled: bool = True
  noiseGateEnabled: bool = True
  enhancerEnabled: bool = True
  compressorEnabled: bool = True
  limiterEnabled: bool = True
  vadEnabled: bool = True
  language: str = "en"
  # works in every window, "off" disables it
  muteHotkey: str = "ctrl+alt+m"
  closeToTray: bool = True
  minimizeToTray: bool = True
  # whether windows starts the program is kept by windows itself, here is only how it opens
  autostartInTray: bool = True
  # the hint about the tray is shown only once
  trayHintShown: bool = False

def loadSettings():
  try:
    stored = json.loads(SETTINGS_PATH.read_text(encoding = "utf-8"))
  except Exception:
    return UserSettings()

  settings = UserSettings()

  if not isinstance(stored, dict):
    return settings

  for field in fields(UserSettings):
    value = stored.get(field.name)

    # the file can be edited by hand, so values of the wrong type are skipped
    if isinstance(value, type(getattr(settings, field.name))):
      setattr(settings, field.name, value)

  return settings

def saveSettings(settings):
  # writes to the disk, so never call it from an audio callback
  try:
    SETTINGS_PATH.write_text(json.dumps(asdict(settings), indent = 2), encoding = "utf-8")
  except OSError as e:
    notice(tr("Settings are not saved: {error}", error = e))
# ---------------------------------------------------------------------------- #