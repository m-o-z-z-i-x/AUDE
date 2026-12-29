# ---------------------------------------------------------------------------- #
# DESCRIPTION: sounddevice helpers for input and virtual output selection
# ---------------------------------------------------------------------------- #

# DEPENDENCIES --------------------------------------------------------------- #
from dataclasses import dataclass

import sounddevice as sd
# ---------------------------------------------------------------------------- #

# LOGIC ---------------------------------------------------------------------- #
VIRTUAL_DEVICE_KEYWORDS = ("virtual", "cable input", "cable output", "vb-audio", "vb-cable")

# routes instead of real devices, they open whatever windows considers default
PSEUDO_DEVICE_KEYWORDS = ("mapper", "primary sound")

NON_MICROPHONE_KEYWORDS = (
  *PSEUDO_DEVICE_KEYWORDS, "stereo mix", "line in", "what u hear", "wave out", "spdif", "digital audio"
)

# windows names devices in its own language
MICROPHONE_KEYWORDS = ("mic", "headset", "микрофон", "гарнитура")

HOST_API_PRIORITY = {
  "Windows WASAPI": 0,
  "MME": 1,
  "Windows DirectSound": 2,
  "Windows WDM-KS": 3
}

@dataclass
class AudioDevice:
  index: int
  name: str
  inputChannels: int
  outputChannels: int
  hostApiName: str

class AudioDeviceManager:
  @staticmethod
  def refresh():
    # portaudio lists the devices once, at its start. never call this with a stream open
    sd._terminate()
    sd._initialize()

  def getHostApiName(self, hostApiIndex):
    try:
      return str(sd.query_hostapis(hostApiIndex)["name"])
    except Exception:
      return "Unknown"

  def _makeDevice(self, index, device):
    return AudioDevice(
      index = index,
      name = str(device["name"]),
      inputChannels = int(device["max_input_channels"]),
      outputChannels = int(device["max_output_channels"]),
      hostApiName = self.getHostApiName(int(device["hostapi"]))
    )

  def _listDevices(self):
    return [self._makeDevice(index, device) for index, device in enumerate(sd.query_devices())]

  def _hostApiPriority(self, device):
    return HOST_API_PRIORITY.get(device.hostApiName, 99)

  def isVirtualDevice(self, deviceName):
    name = deviceName.lower()

    return any(keyword in name for keyword in VIRTUAL_DEVICE_KEYWORDS)

  def _isRealMicrophone(self, device):
    name = device.name.lower()

    if device.inputChannels <= 0:
      return False

    if self.isVirtualDevice(device.name):
      return False

    if any(keyword in name for keyword in NON_MICROPHONE_KEYWORDS):
      return False

    return any(keyword in name for keyword in MICROPHONE_KEYWORDS)

  def _listOnce(self, devices):
    # every api shows the same device under a slightly different name, so only the best one is listed
    priority = min(map(self._hostApiPriority, devices), default = None)

    return sorted(
      (device for device in devices if self._hostApiPriority(device) == priority),
      key = lambda device: (device.name.lower(), device.index)
    )

  def listMicrophones(self):
    return self._listOnce([device for device in self._listDevices() if self._isRealMicrophone(device)])

  def listOutputs(self):
    # real devices are listed too, so the program works where no virtual microphone can be installed
    return self._listOnce([
      device for device in self._listDevices()
      if device.outputChannels > 0
      and not any(keyword in device.name.lower() for keyword in PSEUDO_DEVICE_KEYWORDS)
    ])

  def getDefaultInput(self):
    # the default of portaudio is often the slow MME copy, so the best api is asked for its own default
    if microphones := self.listMicrophones():
      hostApi = sd.query_hostapis(sd.query_devices(microphones[0].index)["hostapi"])
      indexes = [device.index for device in microphones]

      return hostApi["default_input_device"] if hostApi["default_input_device"] in indexes else indexes[0]

    for device in self._listDevices():
      if device.inputChannels > 0 and not self.isVirtualDevice(device.name):
        return device.index

    return None

  def findVirtualOutput(self, preferredHostApi = None):
    # the same api as the microphone if possible, then by priority
    virtual = [
      device for device in self._listDevices()
      if device.outputChannels > 0 and self.isVirtualDevice(device.name)
    ]
    sameApi = [device for device in virtual if device.hostApiName == preferredHostApi]

    return min(sameApi or virtual, key = self._hostApiPriority).index if virtual else None

  def findVirtualMicrophone(self, outputName):
    # a cable plays into one device and is recorded from another. only the driver name in brackets
    # matches, and mme cuts it short
    driver = outputName.partition("(")[2]
    virtual = [
      device for device in self._listDevices()
      if device.inputChannels > 0 and self.isVirtualDevice(device.name)
    ]
    paired = []

    for device in virtual:
      other = device.name.partition("(")[2]

      if driver and other and (driver.startswith(other) or other.startswith(driver)):
        paired.append(device)

    return min(paired or virtual, key = self._hostApiPriority).name if virtual else None
# ---------------------------------------------------------------------------- #