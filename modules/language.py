# ---------------------------------------------------------------------------- #
# DESCRIPTION: interface languages, english lives in the code and russian here
# ---------------------------------------------------------------------------- #

# LOGIC ---------------------------------------------------------------------- #
# no qt here: importing PyQt5 before onnxruntime kills the process
LANGUAGES = ("en", "ru")

RUSSIAN = {
  # state and transport
  "Off": "Выключено",
  "On air": "В эфире",
  "Muted": "Звук выключен",
  "speaking": "вы говорите",
  "Waiting for the microphone": "Жду микрофон",
  "Start": "Старт",
  "Stop": "Стоп",
  "Mute": "Выключить звук",
  "Unmute": "Включить звук",
  "Downloading — {percent}%": "Загрузка — {percent}%",
  "Route your microphone to the virtual device": "Направить голос в виртуальный микрофон",
  "End the session": "Закончить сеанс",
  "Silence yourself — the other app keeps the microphone": "Вас не будет слышно, но микрофон в другой программе останется подключён",
  "From anywhere in Windows: {combo}": "Из любого окна Windows: {combo}",

  # microphones
  "Your microphone": "Ваш микрофон",
  "Which microphone to use — \"Auto\" picks your default one": "Какой микрофон использовать. «Авто» берёт основной микрофон Windows",
  "Microphone level.\nA red end means the microphone is overloaded: lower its volume in the Windows sound settings": "Уровень микрофона.\nКрасный край означает перегруз: убавьте громкость микрофона в настройках звука Windows",
  "Auto (your default microphone)": "Авто (основной микрофон)",
  "Auto": "Авто",
  "In Discord, Zoom, OBS, etc. choose this microphone": "В Discord, Zoom, OBS и т. д. выберите этот микрофон",
  "Other apps do not hear DEVOID by themselves: choose this microphone in their sound settings": "Сами программы DEVOID не слышат: выберите этот микрофон в их настройках звука",
  "The virtual microphone is not installed yet": "Виртуальный микрофон ещё не установлен",
  "Press Start to install it": "Нажмите «Старт», чтобы установить",
  "Only you hear the result, it is played in": "Результат слышите только вы, он звучит здесь",

  # tabs
  "Effects": "Эффекты",
  "Settings": "Настройки",
  "Log": "Журнал",
  "About": "О программе",

  # effects
  "Lo-Cut\nRemoves hum, fans and desk thumps": "Срез низов\nУбирает гул, вентилятор и стук по столу",
  "Noise Gate\nQuiets the pauses between words": "Тихие паузы\nПриглушает шум между словами",
  "Sound Enhancer\nMakes a cheap microphone sound richer": "Улучшение звука\nДелает голос простого микрофона богаче",
  "Compressor\nKeeps every word equally loud": "Ровная громкость\nВсе слова звучат одинаково громко",
  "Limiter\nTames sudden shouts and loud pops": "Защита от перегруза\nСдерживает крики и громкие хлопки",
  "Auto Mute\nLets sound through only while you speak": "Автотишина\nПропускает звук, только пока вы говорите",
  "Removes deep low rumble — fans, traffic, desk thumps": "Убирает низкий гул: вентиляторы, транспорт, удары по столу",
  "Turns down the pauses between words": "Делает тише паузы между словами",
  "Learns how your microphone colors the voice and evens it out, restores missing highs, softens harsh \"s\" sounds": "Запоминает, как микрофон искажает голос, и выравнивает его, возвращает потерянные верха, смягчает резкие «с»",
  "Keeps your voice at a steady, comfortable volume": "Держит голос на ровной, комфортной громкости",
  "Stops sudden loud peaks from distorting": "Не даёт внезапным громким звукам исказиться",
  "Smart mute — passes sound only while you are speaking": "Когда вы молчите, другие не слышат ничего",

  # settings
  "Language": "Язык",
  "Start with Windows": "Запуск с Windows",
  "On air right away": "И сразу в эфире",
  "No": "Нет",
  "Tray": "Трей",
  "Window": "Окно",
  "Starts by itself after you sign in and turns the microphone on.\n\"Tray\" keeps the window hidden, \"Window\" opens it": "Запускается само после входа в Windows и включает микрофон.\n«Трей» оставляет окно скрытым, «Окно» открывает его",
  "Close to tray\nKeeps working, quit from its tray icon": "Закрывать в трей\nРабота идёт, выход через значок в трее",
  "Minimize to tray\nThe window leaves the taskbar as well": "Сворачивать в трей\nОкно исчезает и с панели задач",
  "The microphone keeps working while the window is hidden.\nTo quit, right-click the tray icon and choose Quit": "Микрофон работает и при скрытом окне.\nЧтобы выйти, нажмите правой кнопкой на значок в трее и выберите «Выход»",
  "Minimizing hides the window completely, only the tray icon stays": "Свёрнутое окно скрывается полностью, остаётся только значок в трее",
  "Voice output": "Куда идёт голос",
  "Auto suits every call": "Для звонков — «Авто»",
  "Where the processed sound goes — \"Auto\" finds the virtual microphone.\nAny other device is monitoring only: wear headphones, or your speakers will feed back into the mic": "Куда идёт обработанный звук. «Авто» находит виртуальный микрофон.\nДругое устройство нужно, только чтобы слышать себя: наденьте наушники, иначе колонки попадут в микрофон",
  "Mute shortcut": "Выключить звук",
  "Works in any window": "Из любого окна",
  "Click, then press the keys you want, for example Ctrl+Alt+M.\nEsc keeps the old ones, Delete turns the shortcut off": "Щёлкните и нажмите нужные клавиши, например Ctrl+Alt+M.\nEsc оставит прежние, Delete отключит сочетание",
  "Press the keys": "Нажмите клавиши",
  "Del turns it off": "Del — отключить",
  "Add Ctrl or Alt": "Добавьте Ctrl или Alt",
  "Already in use": "Сочетание занято",
  "Not available": "Недоступно",
  "Not set": "Не задано",

  # about
  "A utility for better microphone sound. Runs on your computer, without the internet": "Утилита, улучшающая звук микрофона. Работает на вашем компьютере, без интернета",
  "Noise removal": "Шумоподавление",
  "Voice delay": "Задержка голоса",
  "Processor load": "Нагрузка",
  "Memory": "Память",
  "Check for updates": "Проверить обновления",
  "Checking...": "Проверяю...",
  "You have the latest version": "У вас последняя версия",
  "Version {version} is out, open its page": "Вышла версия {version}, открыть страницу",
  "Could not check, try again": "Не удалось проверить, повторить",
  "Asks the DEVOID repository on GitHub for the latest version. Needs the internet": "Узнаёт последнюю версию в репозитории DEVOID на GitHub. Нужен интернет",
  "Author: {name}": "Автор: {name}",
  "{load} of one core": "{load} одного ядра",
  "{value} ms": "{value} мс",
  "{value} MB": "{value} МБ",

  # tray
  "Open {name}": "Открыть {name}",
  "Quit": "Выход",
  "Still working in the tray. Right-click the icon to quit.": "Программа работает в трее. Чтобы выйти, нажмите на значок правой кнопкой.",

  # log
  "START — {time}": "СТАРТ — {time}",
  "END — {time}": "КОНЕЦ — {time}",
  "Muted — {time}": "Звук выключен — {time}",
  "Unmuted — {time}": "Звук включён — {time}",
  "Mic: {name}": "Микрофон: {name}",
  "Out: {name}": "Выход: {name}",
  "Mute shortcut unavailable — {problem}": "Сочетание для выключения звука недоступно — {problem}",
  "\"{combo}\" is not a usable shortcut (expected something like ctrl+alt+m)": "«{combo}» не подходит (нужно что-то вроде ctrl+alt+m)",
  "\"{combo}\" is already taken by another program": "«{combo}» уже занято другой программой",
  "windows refused \"{combo}\" (error {error})": "Windows отклонила «{combo}» (ошибка {error})",
  "Realtime stop failed: {error}": "Не удалось остановить: {error}",
  "Could not change the start with Windows: {error}": "Не удалось изменить запуск с Windows: {error}",
  "Virtual output not found": "Виртуальный микрофон не найден",
  "Downloading the noise suppression model...": "Загружается модель шумоподавления...",
  "Download complete. Press Start": "Загрузка завершена. Нажмите «Старт»",
  "Model download failed: {error}": "Не удалось загрузить модель: {error}",
  "Noise suppression unavailable: install pyrnnoise": "Шумоподавление недоступно: установите pyrnnoise",
  "The processor has no time for {model}: using {spare}": "Процессору не хватает времени на {model}: работает {spare}",
  "{model} did not load: using {spare}": "{model} не загрузилась: работает {spare}",
  "{model} failed: {spare} took over": "Сбой {model}: вместо неё работает {spare}",
  "The processor is busy: {spare} took over from {model}": "Процессор занят: вместо {model} работает {spare}",
  "The processor is free again: {model} is back": "Процессор освободился: {model} снова работает",
  "The processor is busy: restored highs are off": "Процессор занят: восстановление верхов выключено",
  "The processor is free again: restored highs are back": "Процессор освободился: восстановление верхов снова включено",
  "Settings are not saved: {error}": "Настройки не сохранены: {error}",
  "Could not check for updates: {error}": "Не удалось проверить обновления: {error}",

  # driver
  "Driver check failed: {error}": "Не удалось проверить драйвер: {error}",
  "Driver error": "Ошибка драйвера",
  "Failed to check or install the virtual audio driver.": "Не удалось проверить или установить драйвер виртуального микрофона.",
  "The virtual microphone is not installed — installing it needs administrator rights.": "Виртуальный микрофон не установлен. Для установки нужны права администратора.",
  "Administrator rights required": "Нужны права администратора",
  "Restart DEVOID as administrator and install it now?": "Перезапустить DEVOID с правами администратора и установить его сейчас?",
  "Virtual microphone could not be installed: {detail}": "Не удалось установить виртуальный микрофон: {detail}",
  "Virtual audio driver": "Драйвер виртуального микрофона",
  "The bundled virtual microphone driver could not be installed.": "Не удалось установить встроенный драйвер виртуального микрофона.",
  "Install VB-CABLE instead, or pick another voice output in Settings to just hear yourself.": "Установите VB-CABLE или выберите в настройках другое устройство, чтобы просто слышать себя.",
  "driver package not found in drivers/virtual-audio-driver": "в папке drivers/virtual-audio-driver нет драйвера",
  "driver installation failed": "установка драйвера не удалась",
  "windows accepted the driver but shows no new device": "Windows приняла драйвер, но новое устройство не появилось",

  # dialogs
  "No microphone found": "Микрофон не найден",
  "No microphone detected. Please connect a microphone and try again.": "Подключите микрофон и попробуйте ещё раз.",
  "No virtual output found": "Виртуальный микрофон не найден",
  "Neural denoiser not found": "Нет модели шумоподавления",
  "The DPDFNet noise suppression model is not installed.": "Модель шумоподавления DPDFNet не установлена.",
  "Download it from HuggingFace (10 MB, once)?\nWithout it the lighter RNNoise is used, which cleans less.": "Загрузить её с HuggingFace (10 МБ, один раз)?\nБез неё работает более простая RNNoise, она чистит хуже.",
  "Download": "Загрузить",
  "Continue without it": "Продолжить без неё",
  "Cancel": "Отмена",
  "{name} is already running — look for its icon in the tray.": "{name} уже работает — найдите его значок в трее.",

  # buttons and menus that come with qt
  "&Yes": "&Да",
  "&No": "&Нет",
  "OK": "ОК",
  "&Copy": "&Копировать",
  "Select All": "Выделить всё"
}

_language = "en"

def setLanguage(language):
  global _language

  _language = language if language in LANGUAGES else "en"

def tr(text, **values):
  # the space before a caption is a gap to the icon, the dictionary does not know it. a phrase
  # without a translation stays in english
  phrase = text.strip(" ")

  if _language == "ru" and phrase in RUSSIAN:
    text = text.replace(phrase, RUSSIAN[phrase])

  return text.format(**values) if values else text
# ---------------------------------------------------------------------------- #