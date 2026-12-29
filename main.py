# ---------------------------------------------------------------------------- #
# DESCRIPTION: entry point, the window and everything it controls
# ---------------------------------------------------------------------------- #

# DEPENDENCIES --------------------------------------------------------------- #
import sys
import time

from os import _exit, environ
from pathlib import Path
from datetime import datetime
from threading import Thread
from subprocess import list2cmdline
from ctypes import WinDLL, byref, c_int, get_last_error, windll

# onnxruntime goes before PyQt5. the other order kills the process without a word, because qt loads
# an older msvc runtime first
import onnxruntime
import psutil
import sounddevice as sd

from PyQt5 import QtCore, QtGui, QtWidgets

from gui import Ui_mainWindow
from modules.audio_devices import AudioDeviceManager
from modules.audio_engine import AudioEngine
from modules.autostart import AUTOSTART_FLAG, isEnabled, programCommand, refreshPath, restartArguments, setEnabled
from modules.denoisers import DpdfnetDenoiser, RnnoiseDenoiser
from modules.driver_manager import VirtualAudioDriverManager
from modules.global_hotkey import GlobalHotkey
from modules.journal import exception, notice, takeMessages
from modules.language import setLanguage, tr
from modules.metadata import APP_NAME, APP_URL, APP_VERSION, AUTHOR, AUTHOR_URL
from modules.model_files import downloadModel, findModel
from modules.settings import loadSettings, saveSettings
from modules.tray_icon import TrayIcon
from modules.updates import findUpdate
from modules.voice_pipeline import VoicePipeline
from modules.window_placement import centerWindow
# ---------------------------------------------------------------------------- #

# WINDOW --------------------------------------------------------------------- #
# qt already follows the windows scale, so anything above 1 pushes the window off the screen
environ["QT_SCALE_FACTOR"] = "1"
environ["QT_AUTO_SCREEN_SCALE_FACTOR"] = "1"
environ["QT_SCALE_FACTOR_ROUNDING_POLICY"] = "PassThrough"

for attribute in (QtCore.Qt.AA_Use96Dpi, QtCore.Qt.AA_UseHighDpiPixmaps, QtCore.Qt.AA_EnableHighDpiScaling):
  QtCore.QCoreApplication.setAttribute(attribute)

ui = Ui_mainWindow()
app = QtWidgets.QApplication([])

# with the window in the tray, closing a dialog must not end the program
app.setQuitOnLastWindowClosed(False)

mainWindow = QtWidgets.QMainWindow()

app.setApplicationName(APP_NAME)
app.setApplicationDisplayName(APP_NAME)
app.setApplicationVersion(APP_VERSION)

def reportError(errorType, error, trace):
  # without this hook an error in a click handler ends the program without a word
  exception(error)

  # there is no log page yet, and the program is about to end
  if "controller" not in globals():
    QtWidgets.QMessageBox.critical(None, APP_NAME, f"{errorType.__name__}: {error}")

  sys.__excepthook__(errorType, error, trace)

sys.excepthook = reportError

def requestAdminRestart():
  # run the same program again as administrator
  target, arguments = programCommand(restartArguments())
  folder = str(Path(sys.argv[0]).resolve().parent)

  return windll.shell32.ShellExecuteW(None, "runas", target, list2cmdline(arguments), folder, 1)

mainWindow.setWindowFlags(
  QtCore.Qt.Window | QtCore.Qt.WindowTitleHint | QtCore.Qt.WindowSystemMenuHint
  | QtCore.Qt.WindowMinimizeButtonHint | QtCore.Qt.WindowCloseButtonHint
)

# only one copy may run, a taken name means it already does
KERNEL32 = WinDLL("kernel32", use_last_error = True)
MUTEX_NAME = f"Global\\{APP_NAME}-singleton"
ERROR_ALREADY_EXISTS = 183

mutex = KERNEL32.CreateMutexW(None, True, MUTEX_NAME)

# started by windows, so nobody waits for the window or can answer a dialog
isAutostart = AUTOSTART_FLAG in sys.argv

if not mutex or get_last_error() == ERROR_ALREADY_EXISTS:
  if isAutostart:
    sys.exit()

  setLanguage(loadSettings().language)
  message = tr("{name} is already running — look for its icon in the tray.", name = APP_NAME)
  QtWidgets.QMessageBox.critical(None, APP_NAME, message)
  sys.exit()

def restartAsAdmin():
  # release the mutex first, or the new copy would see it taken and quit. a result of 32 or less means the user declined
  global mutex

  KERNEL32.CloseHandle(mutex)

  if requestAdminRestart() > 32:
    return True

  mutex = KERNEL32.CreateMutexW(None, True, MUTEX_NAME)

  return False
# ---------------------------------------------------------------------------- #

# LOGIC ---------------------------------------------------------------------- #
class Worker(QtCore.QObject):
  # a daemon thread ends together with the program, while qt aborts the process over a running QThread
  def start(self):
    Thread(target = self._run, daemon = True).start()

class ModelDownloadWorker(Worker):
  downloaded = QtCore.pyqtSignal()
  failed = QtCore.pyqtSignal(str)
  progressChanged = QtCore.pyqtSignal(int)

  def _run(self):
    try:
      downloadModel(progress = self.progressChanged.emit)
      self.downloaded.emit()
    except Exception as e:
      self.failed.emit(str(e))

class UpdateWorker(Worker):
  checked = QtCore.pyqtSignal(str)
  failed = QtCore.pyqtSignal()

  def _run(self):
    try:
      self.checked.emit(findUpdate())
    except Exception as e:
      notice(tr("Could not check for updates: {error}", error = e))
      self.failed.emit()

class Translator(QtCore.QTranslator):
  # feeds the dictionary to the generated gui.py and to the buttons of qt itself
  def translate(self, context, sourceText, disambiguation = None, n = -1):
    return tr(sourceText)

  def isEmpty(self):
    return False

class Controller(QtCore.QObject):
  TIME_FORMAT = "%H:%M:%S"
  ACCENT = "#e0a458"
  # for developers: offer a restart as administrator, remove the virtual microphone on exit
  OFFERS_ADMIN_RESTART = True
  REMOVES_DRIVER_ON_EXIT = False
  # after signing in, windows may show the microphone later than it starts the program
  DEVICE_RETRY_MS = 3000
  DEVICE_ATTEMPTS = 40

  # there is one accent color, so on air is a full dot and muted is a ring. loadingDim blinks with active
  DOTS = {
    "off": "background-color: #6a6a6a",
    "active": f"background-color: {ACCENT}",
    "loadingDim": "background-color: #6e5433",
    "muted": f"background-color: transparent; border: 2px solid {ACCENT}"
  }

  def __init__(self):
    super().__init__()

    # read before anything touches the widgets
    self._settings = loadSettings()

    ui.programName.setText(self._link(APP_NAME, APP_URL, "#dedede"))
    ui.programName.setToolTip(APP_URL)
    ui.programVersion.setText(APP_VERSION)
    ui.programAuthor.setToolTip(AUTHOR_URL)

    self._translator = Translator()

    app.installTranslator(self._translator)
    setLanguage(self._settings.language)
    (ui.russianButton if self._settings.language == "ru" else ui.englishButton).setChecked(True)
    ui.englishButton.clicked.connect(lambda: self._switchLanguage("en"))
    ui.russianButton.clicked.connect(lambda: self._switchLanguage("ru"))

    ui.startStopButton.clicked.connect(lambda: self._toggleSession())
    ui.muteButton.clicked.connect(lambda: self._toggleMute())
    ui.updateButton.clicked.connect(lambda: self._onUpdateClicked())

    self._pageButtons = {
      ui.effectsPage: ui.effectsButton,
      ui.settingsPage: ui.settingsButton,
      ui.logPage: ui.logButton,
      ui.aboutPage: ui.aboutButton
    }

    for page, button in self._pageButtons.items():
      button.clicked.connect(lambda _, page = page: self._showPage(page))

    self._setupTray()

    self._deviceManager = AudioDeviceManager()
    self._driverManager = VirtualAudioDriverManager()
    self._engine = None
    self._isDownloadDeclined = False
    self._isMuted = False
    self._downloadWorker = None
    self._updateWorker = None
    self._updateState = "idle"
    self._newVersion = ""
    self._muteHotkey = None
    self._hotkeyHint = ""
    self._attemptsLeft = 0
    self._retryTimer = QtCore.QTimer()

    self._retryTimer.timeout.connect(self._tryQuietStart)

    # at launch it only writes to the log page, without dialogs
    self._ensureDriverReady(interactive = False)

    self._process = psutil.Process()

    self._applyStoredEffects()

    for checkbox in self._effectCheckboxes():
      checkbox.stateChanged.connect(self._onEffectsChanged)

    self._populateSettings()

    # connected last, so restoring the settings does not write them straight back
    for checkbox in self._effectCheckboxes():
      checkbox.stateChanged.connect(self._persistSettings)

    for checkbox in (ui.closeToTrayCheckbox, ui.minimizeToTrayCheckbox):
      checkbox.stateChanged.connect(self._onTraySettingsChanged)

    # only a choice of the user is stored. a device that is not plugged in yet must not be forgotten
    ui.inputDeviceCombo.activated.connect(lambda: self._onDeviceChosen("inputDevice", ui.inputDeviceCombo))
    ui.outputDeviceCombo.activated.connect(lambda: self._onDeviceChosen("outputDevice", ui.outputDeviceCombo))

    self._setupAutostart()

    self._setupMuteHotkey()

    self._retranslate()
    ui.outputDeviceCombo.currentIndexChanged.connect(self._refreshVirtualMicrophone)

    self._statusTimer = QtCore.QTimer()

    self._statusTimer.timeout.connect(self._updateStatus)
    self._statusTimer.timeout.connect(self._showMessages)
    self._statusTimer.start(100)

    self._memoryTimer = QtCore.QTimer()

    self._memoryTimer.timeout.connect(self._updateMemoryUsage)
    self._memoryTimer.start(1000)

  # -------------------------------------------------------------------------- #
  @staticmethod
  def _link(text, url, color):
    # rich text ignores the stylesheet, so a link carries its own color
    return f"<a href=\"{url}\" style=\"color: {color}; text-decoration: none\">{text}</a>"

  def _switchLanguage(self, language):
    # otherwise an unfinished shortcut keeps its prompt in the old language
    ui.muteHotkeyButton.clearFocus()

    self._settings.language = language

    setLanguage(language)
    self._retranslate()
    self._persistSettings()

  def _retranslate(self):
    # this resets every caption to its text in designer, so the rest is written again after it
    ui.retranslateUi(mainWindow)
    mainWindow.setWindowTitle(APP_NAME)

    ui.inputDeviceCombo.setItemText(0, tr("Auto (your default microphone)"))
    ui.outputDeviceCombo.setItemText(0, tr("Auto"))

    ui.programAuthor.setText(tr("Author: {name}", name = self._link(AUTHOR, AUTHOR_URL, self.ACCENT)))

    self._refreshHotkey()
    self._refreshUpdate()
    self._refreshState()
    self._refreshVirtualMicrophone()
    self._updateDenoiserName()

  # -------------------------------------------------------------------------- #
  def _setupTray(self):
    ui.closeToTrayCheckbox.setChecked(self._settings.closeToTray)
    ui.minimizeToTrayCheckbox.setChecked(self._settings.minimizeToTray)

    self._tray = TrayIcon(mainWindow, ui.mainWidget)
    self._tray.closesToTray = self._settings.closeToTray
    self._tray.minimizesToTray = self._settings.minimizeToTray

    self._tray.startStopAction.triggered.connect(lambda: self._toggleSession())
    self._tray.muteAction.triggered.connect(lambda: self._toggleMute())
    self._tray.quitAction.triggered.connect(app.quit)
    self._tray.windowClosed.connect(app.quit)
    self._tray.windowHidden.connect(self._onWindowHidden)

  def _onTraySettingsChanged(self, *_):
    self._tray.closesToTray = ui.closeToTrayCheckbox.isChecked()
    self._tray.minimizesToTray = ui.minimizeToTrayCheckbox.isChecked()
    self._persistSettings()

  def _onWindowHidden(self):
    # a program that vanished looks closed, while its microphone may still be on air
    if self._settings.trayHintShown:
      return

    self._settings.trayHintShown = True
    self._persistSettings()
    self._tray.showMessage(APP_NAME, tr("Still working in the tray. Right-click the icon to quit."))

  # -------------------------------------------------------------------------- #
  def _setupAutostart(self):
    for button, mode in (
      (ui.autostartOffButton, "off"), (ui.autostartTrayButton, "tray"), (ui.autostartWindowButton, "window")
    ):
      button.clicked.connect(lambda _, mode = mode: self._switchAutostart(mode))

    try:
      refreshPath()
    except OSError as e:
      self._log("[!] " + tr("Could not change the start with Windows: {error}", error = e), isNews = True)

    self._refreshAutostart()

  def _switchAutostart(self, mode):
    try:
      setEnabled(mode != "off")
    except OSError as e:
      self._log("[ERROR] " + tr("Could not change the start with Windows: {error}", error = e))
    else:
      if mode != "off":
        self._settings.autostartInTray = mode == "tray"
        self._persistSettings()

    self._refreshAutostart()

  def _refreshAutostart(self):
    # asked from windows every time, because the task manager can turn it off as well
    button = ui.autostartTrayButton if self._settings.autostartInTray else ui.autostartWindowButton
    (button if isEnabled() else ui.autostartOffButton).setChecked(True)

  def startQuietly(self):
    self._attemptsLeft = self.DEVICE_ATTEMPTS
    self._retryTimer.start(self.DEVICE_RETRY_MS)
    self._tryQuietStart()

  def _tryQuietStart(self):
    if self._attemptsLeft and not self._areDevicesReady():
      self._attemptsLeft -= 1
      self._deviceManager.refresh()
      self._listDevices()

      if not self._areDevicesReady():
        self._refreshState()

        return

    # out of patience it goes on with "Auto", the choice of the user stays in the settings
    self._retryTimer.stop()
    self._startSession(isQuiet = True)
    self._refreshState()
    self._refreshVirtualMicrophone()

  def _areDevicesReady(self):
    for combo, storedName, findDefault in (
      (ui.inputDeviceCombo, self._settings.inputDevice, self._deviceManager.getDefaultInput),
      (ui.outputDeviceCombo, self._settings.outputDevice, self._deviceManager.findVirtualOutput)
    ):
      if combo.currentData() is None and (storedName or findDefault() is None):
        return False

    return True

  # -------------------------------------------------------------------------- #
  def _populateSettings(self):
    for combo in (ui.inputDeviceCombo, ui.outputDeviceCombo):
      # the default delegate ignores the row height of the stylesheet
      combo.setItemDelegate(QtWidgets.QStyledItemDelegate(combo))

    # the picker is narrower than the names it lists
    ui.outputDeviceCombo.view().setMinimumWidth(ui.pages.width())
    self._listDevices()

  def _listDevices(self):
    for combo, caption, devices, storedName in (
      (
        ui.inputDeviceCombo, "Auto (your default microphone)",
        self._deviceManager.listMicrophones(), self._settings.inputDevice
      ),
      (ui.outputDeviceCombo, "Auto", self._deviceManager.listOutputs(), self._settings.outputDevice)
    ):
      combo.clear()
      combo.addItem(tr(caption), None)

      for device in devices:
        combo.addItem(f"{device.name}  [{device.hostApiName}]", device.index)

      self._preselectDevice(combo, storedName)

  def _effectCheckboxes(self):
    return [
      ui.loCutCheckbox, ui.noiseGateCheckbox, ui.enhancerCheckbox,
      ui.compressorCheckbox, ui.limiterCheckbox, ui.vadCheckbox
    ]

  def _applyStoredEffects(self):
    ui.loCutCheckbox.setChecked(self._settings.loCutEnabled)
    ui.noiseGateCheckbox.setChecked(self._settings.noiseGateEnabled)
    ui.enhancerCheckbox.setChecked(self._settings.enhancerEnabled)
    ui.compressorCheckbox.setChecked(self._settings.compressorEnabled)
    ui.limiterCheckbox.setChecked(self._settings.limiterEnabled)
    ui.vadCheckbox.setChecked(self._settings.vadEnabled)

  def _onDeviceChosen(self, setting, combo):
    # the first entry is "Auto", it is stored as an empty name
    setattr(self._settings, setting, combo.currentText() if combo.currentIndex() > 0 else "")
    self._persistSettings()

  def _persistSettings(self, *_):
    self._settings.loCutEnabled = ui.loCutCheckbox.isChecked()
    self._settings.noiseGateEnabled = ui.noiseGateCheckbox.isChecked()
    self._settings.enhancerEnabled = ui.enhancerCheckbox.isChecked()
    self._settings.compressorEnabled = ui.compressorCheckbox.isChecked()
    self._settings.limiterEnabled = ui.limiterCheckbox.isChecked()
    self._settings.vadEnabled = ui.vadCheckbox.isChecked()
    self._settings.closeToTray = ui.closeToTrayCheckbox.isChecked()
    self._settings.minimizeToTray = ui.minimizeToTrayCheckbox.isChecked()

    saveSettings(self._settings)

  def _preselectDevice(self, combo, storedName):
    # a device that is gone leaves the list on "Auto"
    combo.setCurrentIndex(max(0, combo.findText(storedName, QtCore.Qt.MatchExactly) if storedName else 0))

  def _setupMuteHotkey(self):
    # muting matters when the call is in front, so the shortcut works in every window
    self._muteHotkey = GlobalHotkey(self._toggleMute)

    app.installNativeEventFilter(self._muteHotkey)
    self._registerMuteHotkey(self._settings.muteHotkey)

    ui.muteHotkeyButton.captureStarted.connect(self._onHotkeyCaptureStarted)
    ui.muteHotkeyButton.capturing.connect(ui.muteHotkeyHint.setText)
    ui.muteHotkeyButton.captureFinished.connect(self._onHotkeyCaptured)

  @staticmethod
  def _isHotkeyOff(combo):
    return combo.strip().lower() in ("off", "none")

  def _registerMuteHotkey(self, combo):
    self._muteHotkey.unregister()
    self._hotkeyHint = ""

    if self._isHotkeyOff(combo):
      return True

    # a refusal is not fatal, the mute button still works
    if problem := self._muteHotkey.register(combo):
      self._hotkeyHint = "Already in use" if self._muteHotkey.isTaken else "Not available"
      self._log("[!] " + tr("Mute shortcut unavailable — {problem}", problem = problem), isNews = True)

    return not problem

  def _onHotkeyCaptureStarted(self):
    # windows keeps a registered shortcut to itself, so it is released while recording a new one
    self._muteHotkey.unregister()
    ui.muteHotkeyHint.setText(tr("Del turns it off"))

  def _onHotkeyCaptured(self, combo):
    if combo and self._registerMuteHotkey(combo):
      self._settings.muteHotkey = combo
      self._persistSettings()
    else:
      # the old shortcut comes back, but the reason the new one failed stays on screen
      problem = self._hotkeyHint if combo else ""

      self._registerMuteHotkey(self._settings.muteHotkey)
      self._hotkeyHint = self._hotkeyHint or problem

    self._refreshHotkey()

  def _refreshHotkey(self):
    combo = self._settings.muteHotkey
    caption = ui.muteHotkeyButton.caption(combo)
    toolTip = tr("Silence yourself — the other app keeps the microphone")

    if self._muteHotkey.isRegistered:
      toolTip += "\n" + tr("From anywhere in Windows: {combo}", combo = caption)

    ui.muteHotkeyButton.setText(tr("Not set") if self._isHotkeyOff(combo) else caption)
    ui.muteHotkeyHint.setText(tr(self._hotkeyHint or "Works in any window"))
    ui.muteButton.setToolTip(toolTip)

  # -------------------------------------------------------------------------- #
  def _log(self, message, isNews = False):
    # an error opens the log, news only mark its button
    ui.logPanel.appendPlainText(f"{message}\n")

    if message.startswith("[ERROR]"):
      self._showPage(ui.logPage)

      # an open page helps nobody while the window is in the tray
      if not mainWindow.isVisible():
        self._tray.showMessage(APP_NAME, message.removeprefix("[ERROR] "), self._tray.Warning)
    elif isNews and ui.pages.currentWidget() is not ui.logPage:
      ui.logButton.setNews(True)

  def _showPage(self, page):
    ui.pages.setCurrentWidget(page)
    self._pageButtons[page].setChecked(True)

    if page is ui.logPage:
      ui.logButton.setNews(False)
    elif page is ui.settingsPage:
      self._refreshAutostart()
    elif page is ui.aboutPage:
      self._updateMemoryUsage()

  # -------------------------------------------------------------------------- #
  def _refreshVirtualMicrophone(self, *_):
    # everybody misses this step: the other program has to listen to the virtual microphone
    outputDevice = ui.outputDeviceCombo.currentData()

    if outputDevice is None:
      outputDevice = self._deviceManager.findVirtualOutput()

    if outputDevice is None:
      caption, name = tr("The virtual microphone is not installed yet"), tr("Press Start to install it")
    else:
      outputName = str(sd.query_devices(outputDevice)["name"])
      isVirtual = self._deviceManager.isVirtualDevice(outputName)

      if isVirtual and (microphone := self._deviceManager.findVirtualMicrophone(outputName)):
        caption, name = tr("In Discord, Zoom, OBS, etc. choose this microphone"), microphone
      else:
        caption, name = tr("Only you hear the result, it is played in"), outputName

    ui.virtualMicCaption.setText(caption)
    ui.virtualMicName.setText(name)

  # -------------------------------------------------------------------------- #
  def _refreshState(self):
    # everything is derived from the session, because a click flips the button even when the start fails
    engine = self._engine
    isRunning = engine is not None
    state = "off" if not isRunning else "muted" if self._isMuted else "active"
    stateName = {"off": tr("Off"), "active": tr("On air"), "muted": tr("Muted")}[state]

    self._setDot(ui.stateDot, state)
    ui.stateName.setText(stateName)
    ui.voiceActivity.setText("")

    if self._retryTimer.isActive():
      stateName = tr("Waiting for the microphone")
      self._setDot(ui.stateDot, "loadingDim")
      ui.stateName.setText(stateName)

    self._tray.setState(state, stateName)
    self._tray.show()

    ui.startStopButton.setChecked(isRunning)
    ui.startStopButton.setText(tr(" Stop") if isRunning else tr(" Start"))
    ui.startStopButton.setToolTip(tr("End the session" if isRunning else "Route your microphone to the virtual device"))
    ui.muteButton.setEnabled(isRunning)
    ui.muteButton.setChecked(state == "muted")
    ui.muteButton.setText(tr(" Unmute") if state == "muted" else tr(" Mute"))

    # devices are opened once per session, so switching them means stopping first
    ui.inputDeviceCombo.setEnabled(not isRunning)
    ui.outputDeviceCombo.setEnabled(not isRunning)

    ui.spectrumWidget.setSource(engine.getSpectrumSamples if state == "active" else None)
    ui.levelMeter.setSource(engine.takeInputPeak if isRunning else None)

  def _setDot(self, label, state):
    label.setStyleSheet(f"{self.DOTS[state]}; border-radius: {label.width() // 2}px;")

  def _updateDenoiserName(self):
    ui.denoiserName.setText((DpdfnetDenoiser if findModel() else RnnoiseDenoiser).NAME)

  # -------------------------------------------------------------------------- #
  def _onEffectsChanged(self, *_):
    if self._engine:
      self._engine.configureEffects(**self._effectSwitches())

  def _effectSwitches(self):
    return {
      "highPassEnabled": ui.loCutCheckbox.isChecked(),
      "gateEnabled": ui.noiseGateCheckbox.isChecked(),
      "enhancerEnabled": ui.enhancerCheckbox.isChecked(),
      "compressorEnabled": ui.compressorCheckbox.isChecked(),
      "limiterEnabled": ui.limiterCheckbox.isChecked(),
      "vadEnabled": ui.vadCheckbox.isChecked()
    }

  # -------------------------------------------------------------------------- #
  def _ensureDriverReady(self, interactive = True):
    # an interactive check follows a press of Start and may offer a restart as administrator
    try:
      driverState = self._driverManager.ensureInstalled()
    except Exception as e:
      self._log("[ERROR] " + tr("Driver check failed: {error}", error = e))

      if interactive:
        message = tr("Failed to check or install the virtual audio driver.")
        QtWidgets.QMessageBox.critical(mainWindow, tr("Driver error"), f"{message}\n\n{e}")

      return False

    # a virtual device is all that is needed, rights matter only for installing one
    if driverState.isInstalled:
      return True

    if not driverState.isAdmin:
      # at launch it is only a hint, maybe the user just wants to hear the result
      message = tr("The virtual microphone is not installed — installing it needs administrator rights.")
      self._log(f"{'[ERROR]' if interactive else '[!]'} {message}", isNews = True)

      if interactive and self.OFFERS_ADMIN_RESTART:
        answer = QtWidgets.QMessageBox.question(
          mainWindow,
          tr("Administrator rights required"),
          message + "\n\n" + tr("Restart DEVOID as administrator and install it now?"),
          QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
          QtWidgets.QMessageBox.Yes
        )

        # the new copy installs the driver by itself
        if answer == QtWidgets.QMessageBox.Yes and restartAsAdmin():
          app.quit()

      return False

    detail = tr(driverState.message)
    message = tr("Virtual microphone could not be installed: {detail}", detail = detail)
    self._log(f"{'[ERROR]' if interactive else '[!]'} {message}", isNews = True)

    if interactive:
      QtWidgets.QMessageBox.warning(
        mainWindow,
        tr("Virtual audio driver"),
        "\n\n".join(filter(None, [
          tr("The bundled virtual microphone driver could not be installed."),
          detail,
          tr("Install VB-CABLE instead, or pick another voice output in Settings to just hear yourself.")
        ]))
      )

    return False

  # -------------------------------------------------------------------------- #
  def _updateStatus(self):
    try:
      if self._engine:
        stats = self._engine.getStats()

        ui.voiceActivity.setText(tr("speaking") if stats.isSpeech and not stats.isMuted else "")
        ui.voiceDelay.setText(tr("{value} ms", value = f"{stats.latencyMs:.0f}"))
        # the sum of two threads, and past one core it would read like an error
        ui.cpuLoad.setText(tr("{load} of two cores", load = f"{stats.load / 2:.0%}"))
        ui.denoiserName.setText(stats.denoiser)
      else:
        ui.voiceDelay.setText("—")
        ui.cpuLoad.setText("—")
    except Exception:
      # the timer may fire once more while qt removes the widgets on exit
      pass

  def _updateMemoryUsage(self):
    # memory of this program alone, as in the task manager. counting takes 5 ms, so only for an open page
    if ui.aboutPage.isVisible():
      megabytes = self._process.memory_full_info().uss / 1024 / 1024
      ui.memoryUsage.setText(tr("{value} MB", value = f"{megabytes:.1f}"))

  # -------------------------------------------------------------------------- #
  def _showMessages(self):
    # other threads must not touch the widgets, so what they report is collected here
    for kind, text, moment in takeMessages():
      self._log(f"{kind} {text} — {moment.strftime(self.TIME_FORMAT)}", isNews = True)

  # -------------------------------------------------------------------------- #
  def _onUpdateClicked(self):
    # only on a click: the program promises not to go online by itself
    if self._updateState == "found":
      # the click has already flipped the button
      self._refreshUpdate()
      QtGui.QDesktopServices.openUrl(QtCore.QUrl(APP_URL))

      return

    self._updateWorker = UpdateWorker()
    self._updateWorker.checked.connect(self._onUpdateChecked)
    self._updateWorker.failed.connect(self._onUpdateFailed)
    self._updateWorker.start()
    self._setUpdateState("checking")

  def _onUpdateChecked(self, version):
    self._newVersion = version
    self._setUpdateState("found" if version else "latest")

  def _onUpdateFailed(self):
    self._setUpdateState("failed")

  def _setUpdateState(self, state):
    self._updateState = state
    self._refreshUpdate()

  def _refreshUpdate(self):
    # the accent color means there is something to pick up
    ui.updateButton.setEnabled(self._updateState != "checking")
    ui.updateButton.setChecked(self._updateState == "found")

    ui.updateButton.setText({
      "idle": tr(" Check for updates"),
      "checking": tr(" Checking..."),
      "latest": tr(" You have the latest version"),
      "found": tr(" Version {version} is out, open its page", version = self._newVersion),
      "failed": tr(" Could not check, try again")
    }[self._updateState])

  # -------------------------------------------------------------------------- #
  def _offerModelDownload(self):
    dialog = QtWidgets.QMessageBox(mainWindow)

    dialog.setWindowTitle(tr("Neural denoiser not found"))
    dialog.setText(tr("The DPDFNet noise suppression model is not installed."))

    dialog.setInformativeText(tr(
      "Download it from HuggingFace (10 MB, once)?\n"
      "Without it the lighter RNNoise is used, which cleans less."
    ))

    downloadButton = dialog.addButton(tr("Download"), QtWidgets.QMessageBox.AcceptRole)
    skipButton = dialog.addButton(tr("Continue without it"), QtWidgets.QMessageBox.DestructiveRole)

    dialog.addButton(tr("Cancel"), QtWidgets.QMessageBox.RejectRole)
    dialog.setDefaultButton(downloadButton)
    dialog.exec_()

    clicked = dialog.clickedButton()

    if clicked == downloadButton:
      self._startModelDownload()

      return "download"

    if clicked == skipButton:
      return "skip"

    return "cancel"

  def _startModelDownload(self):
    self._log("[!] " + tr("Downloading the noise suppression model..."))
    ui.startStopButton.setEnabled(False)
    self._onDownloadProgress(0)

    self._downloadWorker = ModelDownloadWorker()
    self._downloadWorker.downloaded.connect(self._onDownloadFinished)
    self._downloadWorker.failed.connect(self._onDownloadFailed)
    self._downloadWorker.progressChanged.connect(self._onDownloadProgress)
    self._downloadWorker.start()

  def _onDownloadProgress(self, percent):
    ui.stateName.setText(tr("Downloading — {percent}%", percent = percent))
    self._setDot(ui.stateDot, "active" if int(time.time() * 3) % 2 else "loadingDim")

  def _onDownloadFinished(self):
    self._log("[OK] " + tr("Download complete. Press Start"))
    ui.startStopButton.setEnabled(True)
    self._refreshState()
    self._updateDenoiserName()

  def _onDownloadFailed(self, error):
    self._log("[ERROR] " + tr("Model download failed: {error}", error = error))
    ui.startStopButton.setEnabled(True)
    self._refreshState()
    self._updateDenoiserName()

  # -------------------------------------------------------------------------- #
  def _toggleSession(self):
    # the tray menu works even behind an open dialog and during a download, when the button does not
    if app.activeModalWidget() or not ui.startStopButton.isEnabled():
      return

    # a press of Start does not wait any longer
    self._retryTimer.stop()

    # undo the flip of the click, a dialog may stay open for a while
    self._refreshState()
    (self._stopSession if self._engine else self._startSession)()
    self._refreshState()
    self._refreshVirtualMicrophone()

  def _startSession(self, isQuiet = False):
    # a quiet start has nobody to answer a dialog, so it only writes to the log. an error there shows a tray message
    try:
      # asked once per launch, a refusal is an answer
      if not isQuiet and findModel() is None and not self._isDownloadDeclined:
        action = self._offerModelDownload()

        if action != "skip":
          return

        self._isDownloadDeclined = True

      startTime = datetime.now()
      ui.logPanel.clear()
      self._log("[!] " + tr("START — {time}", time = startTime.strftime(self.TIME_FORMAT)))

      if isQuiet and findModel() is None:
        message = tr("{model} did not load: using {spare}", model = DpdfnetDenoiser.NAME, spare = RnnoiseDenoiser.NAME)
        self._log(f"[!] {message}", isNews = True)

      # a device picked by hand wins over "Auto"
      inputDevice = ui.inputDeviceCombo.currentData()

      if inputDevice is None:
        inputDevice = self._deviceManager.getDefaultInput()

      if inputDevice is None:
        message = tr("No microphone detected. Please connect a microphone and try again.")

        if isQuiet:
          self._log(f"[ERROR] {message}")
        else:
          QtWidgets.QMessageBox.warning(mainWindow, tr("No microphone found"), message)

        return

      inputDeviceInfo = sd.query_devices(inputDevice)
      inputHostApi = self._deviceManager.getHostApiName(int(inputDeviceInfo["hostapi"]))
      outputDevice = ui.outputDeviceCombo.currentData()

      # a device picked by hand needs no driver, so the program works where none can be installed
      if outputDevice is None:
        if not self._ensureDriverReady(interactive = not isQuiet) and not isQuiet:
          return

        outputDevice = self._deviceManager.findVirtualOutput(inputHostApi)

      if outputDevice is None:
        self._log("[ERROR] " + tr("Virtual output not found"))

        if isQuiet:
          return

        message = tr("Install VB-CABLE instead, or pick another voice output in Settings to just hear yourself.")
        QtWidgets.QMessageBox.warning(mainWindow, tr("No virtual output found"), message)

        return

      outputDeviceInfo = sd.query_devices(outputDevice)
      outputChannels = max(1, int(outputDeviceInfo["max_output_channels"]))

      self._engine = AudioEngine(
        inputDevice = inputDevice,
        outputDevice = outputDevice,
        sampleRate = 48000,
        blockSize = 480,
        outputChannels = min(outputChannels, 2),
        pipeline = VoicePipeline(sampleRate = 48000, blockSize = 480)
      )

      self._engine.configureEffects(**self._effectSwitches())
      self._engine.start()

      self._isMuted = False

      self._log(tr("Mic: {name}", name = inputDeviceInfo["name"]))
      self._log(tr("Out: {name}", name = outputDeviceInfo["name"]))
    except Exception as e:
      self._engine = None
      self._log(f"[ERROR] {e}")

  def _stopSession(self):
    try:
      self._engine.stop()
      self._engine = None
      self._isMuted = False
      self._updateDenoiserName()

      endTime = datetime.now()
      self._log("[!] " + tr("END — {time}", time = endTime.strftime(self.TIME_FORMAT)))
    except Exception as e:
      self._log("[ERROR] " + tr("Realtime stop failed: {error}", error = e))

  def _toggleMute(self):
    # the shortcut works with the window hidden, so the log line is the only trace of it
    if not self._engine:
      return

    self._isMuted = not self._isMuted
    self._engine.setMuted(self._isMuted)
    self._refreshState()

    now = datetime.now().strftime(self.TIME_FORMAT)
    self._log("[!] " + tr("Muted — {time}" if self._isMuted else "Unmuted — {time}", time = now))

  # -------------------------------------------------------------------------- #
  def cleanup(self):
    try:
      self._statusTimer.stop()
      self._retryTimer.stop()

      # otherwise a dead icon stays in the tray until the pointer passes over it
      self._tray.hide()

      # windows keeps the shortcut of a dead process for a while, and the next launch would find it taken
      if self._muteHotkey:
        self._muteHotkey.unregister()

      if self._engine:
        self._engine.stop()
        self._engine = None

      # without the driver the next launch would ask for administrator rights again
      if self.REMOVES_DRIVER_ON_EXIT:
        self._driverManager.cleanup()
    except Exception:
      # the window is gone, nobody is left to read about it
      pass
# ---------------------------------------------------------------------------- #

# FINISH --------------------------------------------------------------------- #
ui.setupUi(mainWindow)

# dark title bar. windows older than 10 20H1 refuses it, which is harmless
DWMWA_USE_IMMERSIVE_DARK_MODE = 20
windowHandle = int(mainWindow.winId())
windll.dwmapi.DwmSetWindowAttribute(windowHandle, DWMWA_USE_IMMERSIVE_DARK_MODE, byref(c_int(1)), 4)

# a window hidden without a tray icon could never be opened
if not (isAutostart and loadSettings().autostartInTray and TrayIcon.isSystemTrayAvailable()):
  centerWindow(mainWindow)
  mainWindow.show()

controller = Controller()

if isAutostart:
  controller.startQuietly()

exitCode = app.exec_()
controller.cleanup()

# python frees the widgets of qt in random order on its way out and sometimes crashes, so that part is skipped
_exit(exitCode)
# ---------------------------------------------------------------------------- #