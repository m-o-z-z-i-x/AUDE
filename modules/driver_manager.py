# ---------------------------------------------------------------------------- #
# DESCRIPTION: installs and removes the virtual audio driver
# ---------------------------------------------------------------------------- #

# DEPENDENCIES --------------------------------------------------------------- #
import time
import ctypes
import subprocess

from dataclasses import dataclass, replace

from modules.audio_devices import AudioDeviceManager
from modules.paths import APP_ROOT
# ---------------------------------------------------------------------------- #

# LOGIC ---------------------------------------------------------------------- #
@dataclass
class DriverState:
  isAdmin: bool
  isInstalled: bool
  message: str = ""

class VirtualAudioDriverManager:
  DRIVER_DIR = APP_ROOT / "drivers" / "virtual-audio-driver"

  def __init__(self):
    self._deviceManager = AudioDeviceManager()
    self._wasInstalledByApp = False

  def ensureInstalled(self):
    # there is no check of the windows version, pnputil refuses by itself and says why
    state = self._getState()

    if state.isInstalled or not state.isAdmin:
      return state

    if not (infPath := self._findInfPath()):
      return replace(state, message = "driver package not found in drivers/virtual-audio-driver")

    result = self._runPnputil("/add-driver", str(infPath), "/install")

    if result.returncode != 0:
      message = (result.stderr or result.stdout).strip()

      return replace(state, message = message or "driver installation failed")

    # windows needs a moment to show the new device
    self._wasInstalledByApp = True
    time.sleep(1.0)

    return replace(self._getState(), message = "windows accepted the driver but shows no new device")

  def cleanup(self):
    if not self._wasInstalledByApp or not self._isAdmin():
      return

    if not (infPath := self._findInfPath()):
      return

    for instanceId in self._findInstanceIds():
      self._runPnputil("/remove-device", instanceId)

    if publishedName := self._findPublishedName(infPath.name):
      result = self._runPnputil("/delete-driver", publishedName, "/uninstall", "/force")
      self._wasInstalledByApp = result.returncode != 0

  def _getState(self):
    return DriverState(
      isAdmin = self._isAdmin(),
      isInstalled = self._deviceManager.findVirtualOutput() is not None
    )

  @staticmethod
  def _isAdmin():
    try:
      return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
      return False

  @staticmethod
  def _runPnputil(*arguments):
    # without the flag a console window flashes up. console programs answer in the oem code page
    return subprocess.run(
      ["pnputil", *arguments],
      capture_output = True,
      encoding = "oem",
      errors = "replace",
      creationflags = subprocess.CREATE_NO_WINDOW
    )

  def _findInfPath(self):
    return next(self.DRIVER_DIR.rglob("*.inf"), None)

  def _findInstanceIds(self):
    result = self._runPnputil("/enum-devices", "/class", "Media")

    if result.returncode != 0:
      return []

    lines = [line.strip() for line in result.stdout.splitlines()]
    instanceIds = [line.split(":", 1)[-1].strip() for line in lines if line.lower().startswith("instance id")]

    return [value for value in instanceIds if "virtualaudiodriver" in value.replace("\\", "").lower()]

  def _findPublishedName(self, originalName):
    # windows renames an installed driver to oemNN.inf and lists that name right before the original
    result = self._runPnputil("/enum-drivers")

    if result.returncode != 0:
      return None

    publishedName = None

    for line in result.stdout.splitlines():
      label, _, value = line.strip().partition(":")

      if label.lower().startswith("published name"):
        publishedName = value.strip()
      elif label.lower().startswith("original name") and originalName.lower() in value.lower():
        return publishedName

    return None
# ---------------------------------------------------------------------------- #