<p>
  <img src="./res/readme/banner-en.svg" width="100%" alt="DEVOID — Your microphone deserves better">
</p>

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=for-the-badge)](./LICENSE)
[![Latest Release](https://img.shields.io/github/v/release/m-o-z-z-i-x/DEVOID?style=for-the-badge)](https://github.com/m-o-z-z-i-x/DEVOID/releases)
![Last Commit](https://img.shields.io/github/last-commit/m-o-z-z-i-x/DEVOID?v=1&style=for-the-badge)
![Stars](https://img.shields.io/github/stars/m-o-z-z-i-x/DEVOID?v=1&style=for-the-badge)

DEVOID is a Windows program that improves the sound of your microphone while you speak. It removes noise
with a neural network, makes your voice cleaner and more even, and mutes the microphone when you are
silent. The processed voice goes to a virtual microphone that you can choose in Discord, Zoom, OBS and
other programs. An ordinary home computer is enough, no graphics card needed

This tool exists because of my old microphone, which constantly crackled, hummed and hissed. I looked
for a program that would fix this, but nothing I found online satisfied me, so I decided to write my own

☝ In the future I plan to release a machine learning model of my own that will make DEVOID work even
better. But for now I am limited by hardware: my ambitions would fill a whole server room, and all I have is one
hard-working computer ¯\\\_(ツ)\_/¯

It is the most complex project I have ever made. I have been working on it since the end of 2025, and it
is still far from finished: DEVOID will keep getting better

> [!IMPORTANT]
>
> **Privacy First:** All audio processing is performed **locally on your device** — no telemetry, no
> cloud inference, and your voice is never written to disk (the audio path is a pure stream, there is
> no recording feature). Sound processing never needs the internet. DEVOID goes online in two
> cases only, and only when you ask for it:
> - **downloading the noise suppression model** from HuggingFace — once, with your consent
> - **checking for updates** — when you press the button on the About page. The program reads the version
>   number from this repository, compares it with the one you use and tells whether there is a newer one

> [!NOTE]
>
> DEVOID runs **without administrator rights**. They are asked for only when the virtual
> microphone still has to be installed — a virtual mic is a real Windows driver, and no library can
> conjure one up in user mode. Once installed it stays, so every later launch starts straight up.
> Without it DEVOID still works as a monitor: pick your headphones under **Settings → Voice output**

## 🖥️ Screenshots

<table>
  <tr>
    <td align="center" width="33%"><img src="./res/screenshots/en/1-off.png" alt="Before Start"><br>1. Before Start</td>
    <td align="center" width="33%"><img src="./res/screenshots/en/2-on-air.png" alt="On air"><br>2. On air</td>
    <td align="center" width="33%"><img src="./res/screenshots/en/3-muted.png" alt="Muted"><br>3. Muted</td>
  </tr>
  <tr>
    <td align="center" width="33%"><img src="./res/screenshots/en/4-settings.png" alt="Settings"><br>4. Settings</td>
    <td align="center" width="33%"><img src="./res/screenshots/en/5-log.png" alt="Log"><br>5. Log</td>
    <td align="center" width="33%"><img src="./res/screenshots/en/6-about.png" alt="About"><br>6. About</td>
  </tr>
</table>

---

## 🎧 Demo

A fully synthetic demo — offline TTS speech mixed with heavy noise and pushed through the
**real DEVOID streaming pipeline**, exactly as it runs live:

- 🎤 [demo-input.wav](./res/demo/demo-input.wav) — the raw "microphone" signal
- ✨ [demo-processed.wav](./res/demo/demo-processed.wav) — what your interlocutors hear

<img src="./res/demo/spectrogram.png" width="100%" alt="Before/after spectrogram: noise wall on input, clean gated speech on output">

---

## 🚀 Key Features

- **🔇 Neural Denoising** - DPDFNet-2 cleans the voice at the full 48 kHz, on the CPU alone. RNNoise takes over when the model is not installed or the machine cannot keep up, and steps back when it can; the About page shows which of the two is working
- **🩹 Voice Repair** - A denoiser takes a part of the voice along with the noise. Together with DPDFNet, DEVOID gives word ends and dulled highs back, and rebuilds the highs a loud noise has covered from what it learned about your voice in quiet
- **🎚️ Voice Enhancement** - High-pass filter, automatic level that keeps every word equally loud, an equalizer that learns your microphone, highs above 8 kHz rebuilt by a small neural network when the microphone lacks them, de-esser, three-band compressor and look-ahead limiter
- **🗣️ Voice Gating** - Fades the output out when you are not speaking. It opens 10 ms ahead of the sound, so the first consonant survives
- **💻 CPU-Only & Offline** - No GPU, no CUDA, no PyTorch. The internet is needed only to download the model once and to check for updates when you ask. The work is split between two processor cores, so the voice stays on time next to a game, and takes about a third of both on a Ryzen 5 2600. When even that is not enough, the restored highs or DPDFNet step aside and return only after a silent trial
- **📊 Spectrum Visualization** - Real-time frequency spectrum of the signal that actually leaves the app, taken after the gate
- **🖥️ User-friendly GUI** - Pick your microphone, press Start. One look tells whether you are on air or muted, how loud the microphone is and whether it is overloaded

---

## 🛠️ Using

DEVOID routes your microphone into a virtual audio device in real time. Select that virtual device as
the microphone in your call/streaming app to use the processed signal

- **Start / Stop** - One button starts and ends the realtime pipeline (mic → microphone correction → denoise → voice chain → virtual mic). The line above the spectrum says **Off**, **On air** or **Muted**
- **Mute / Unmute** - Silences the output; the pipeline and the virtual device stay alive, so the other app does not lose the microphone. **Ctrl+Alt+M** does the same from anywhere in Windows, without leaving the call; the shortcut is changed under **Settings → Mute shortcut**
- **Your microphone** - Choose the microphone to capture ("Auto" picks your default one). The list holds the devices Windows reports as microphones or headsets; the picker is locked while the pipeline runs, so switching mics means pressing Stop first
- **In Discord, Zoom, OBS, etc. choose this microphone** - The name to pick in the other app; any program that uses a microphone will do. That is the whole setup: DEVOID plays the cleaned voice into it, the app listens to it
- **Level strip** - How loud the microphone is, before any processing. A red end means it is overloaded
- **Effect switches** - Six switches control the chain live, while audio is flowing:
  - **Lo-Cut** — removes deep low rumble (fans, traffic, desk thumps)
  - **Noise Gate** — turns down the pauses between words
  - **Sound Enhancer** — learns how your microphone colors the voice and evens it out, restores the highs it did not record, softens harsh "s" sounds. Give it a few seconds of speech in quiet to learn
  - **Compressor** — keeps your voice at a steady, comfortable volume, word by word (includes auto-gain, up to +36 dB for very quiet microphones)
  - **Limiter** — stops sudden loud peaks from distorting
  - **Auto Mute** — passes sound only while you are speaking
- **Tray** - Closing or minimizing the window hides it in the tray while DEVOID keeps working. The icon shows whether you are on air; right-click it to mute, stop or quit. The window always opens in the center of the screen
- **Settings** - Switch the language between English and Russian, choose **Start with Windows** (DEVOID starts after you sign in and turns the microphone on by itself, hidden in the tray or with its window open), turn either tray option off, or change the **Voice output**. "Auto" finds the virtual microphone (and offers to install it if it is missing); headphones or speakers only play the result to you — prefer headphones, or your speakers will feed straight back into the mic. **Mute shortcut** takes the keys you press: `Ctrl`, `Alt`, `Shift` or `Win` with a letter, a digit or F1–F24; `Esc` keeps the old ones, `Delete` turns the shortcut off
- **Log** - What happened during the session. There is no log file, everything is shown here. It opens by itself when something fails, and a dot on its button means there is something new to read
- **About** - The version, the active denoiser, the voice delay, the load of the two processor cores, the memory in use. **Check for updates** compares your version with the latest one in this repository, and needs the internet at that moment

On "Auto" DEVOID takes a device that looks virtual (the bundled driver, VB-CABLE, …),
preferring one on the same host API as your microphone. If you have several, pick yours under
**Voice output** once

> [!TIP]
>
> Noise suppression is always on. The first press of Start offers to download the DPDFNet model
> (10 MB); decline it and the lighter RNNoise does the job. An executable you build yourself already
> contains the model
>
> If loud words crackle or the level strip turns red, lower the microphone level in the Windows sound
> settings: a signal that is already clipped cannot be repaired, while a quiet one is brought up
> automatically

### Latency

The engine reports its own latency on the About page: the denoiser (50 ms for DPDFNet, 20 ms for
RNNoise), 10 ms of look-ahead, about 1 ms for the restored highs, and the blocks waiting in the
queues — typically **around 100 ms** with DPDFNet and **70 ms** with RNNoise. Whatever your microphone
and the virtual device buffer internally adds on top of that

---

## ⚙️ Configuration

There is nothing to configure before the first start. Everything you choose in the window — the devices,
the effect switches, the language, the tray options, how the window opens at the start of Windows, the mute shortcut — is remembered in
`settings.json` next to the program. The file appears as soon as there is something to remember; delete
it to start over

---

## 🔨 Develop

### 🔧 Requirements

- **Windows 10/11.** A virtual microphone is a kernel-mode driver — Windows has no user-mode API to
  create one, so something has to be installed once. DEVOID ships that driver package and installs it
  with `pnputil` when you let it elevate. Two caveats worth knowing before you rely on it:
  - the bundled package declares Windows 11 (build 22000+) in its `.inf`, so `pnputil` refuses it on
    Windows 10
  - it is signed by SignPath Foundation, not by the Microsoft attestation portal, so a stock machine
    with driver signature enforcement can reject it as well

  When that happens, install [VB-CABLE](https://vb-audio.com/Cable/) once and DEVOID picks it up
  automatically — or just select a real output device and use DEVOID as a monitor
- **Administrator rights** — only for that one installation, never for routing audio
- Python 3.11+
- Essential packages
  ```bash
  PyQt5 numpy scipy sounddevice psutil onnxruntime pyrnnoise
  ```

### ⚡️ Quick Setup Guide

- **Clone & Open Project**
  ```bash
  git clone https://github.com/m-o-z-z-i-x/DEVOID.git
  cd DEVOID
  code .
  ```
- **Set Up Virtual Environment**
  - In VS Code
    - Open terminal (`Ctrl+~`/`Ctrl+Shift+~`)
    - Run
      ```bash
      python -m venv .venv
      ```
  - **Restart VS Code terminal** to auto-activate `.venv`
- **Install Dependencies**
  ```bash
  pip install -r requirements.txt
  ```
- **Download the model** *(optional — the app offers to download it on the first press of Start)*
  - [HuggingFace: Ceva-IP/DPDFNet](https://huggingface.co/Ceva-IP/DPDFNet) → `onnx/dpdfnet2_48khz_hr.onnx` into `models/DPDFNet/`
- **Run**
  ```bash
  python main.py
  ```
  Nothing is elevated at startup. To never even be offered the elevated restart while developing, set
  `OFFERS_ADMIN_RESTART` to `False` in `main.py`

### 🏗️ Build

```bash
python build.py
```

Nuitka produces a portable `dist/DEVOID.exe` with the driver package and the model bundled inside. It needs
no installation and no Python: put it into any folder, and it keeps `settings.json` right there.
The first build downloads a compiler and takes a while

### 🎨 GUI

  - Open `ui/gui.ui` in `Designer`
    ```bash
    .venv/Scripts/designer.exe
    ```
  - Convert it to `gui.py`
    ```bash
    .venv/Scripts/pyuic5 ./ui/gui.ui -o ./gui.py --import-from=modules --resource-suffix=
    ```
  - Icons are in `res/icons`. After changing them or `res/qrc/resources.qrc`, rebuild the resources
    ```bash
    .venv/Scripts/pyrcc5 res/qrc/resources.qrc -o modules/resources.py
    ```

> [!TIP]
>
> `gui.py` is generated, so edit only `ui/gui.ui` and convert it to `gui.py`. The `Convert UI to PY`
> task of VS Code does it before every run

---

## 🌟 Future Roadmap

**Done**
- [x] **High-pass Filter** - Removes frequencies below 75 Hz (Lo-Cut)
- [x] **Neural Noise Suppression** - Streaming DPDFNet-2 at 48 kHz, with RNNoise for slow machines
- [x] **Voice Activity Detection** - Look-ahead gating that needs no model of its own
- [x] **Voice Repair** - Returns what the denoiser takes from the voice
- [x] **Sound Enhancer** - Automatic correction of the microphone's color and restored highs
- [x] **AGC Module** - Automatic Gain Control for consistent audio levels (part of the Compressor toggle)
- [x] **Device Selection UI** - Pick the microphone and the output device from the GUI
- [x] **Settings Persistence** - Effect switches and device choice survive a restart
- [x] **Two Languages** - English and Russian, switched on the fly
- [x] **Two Processor Cores** - Noise removal on one, the rest of the voice processing on the other
- [x] **Start with Windows** - On air right after you sign in, in the tray or with the window open
- [x] **Tray** - Works with the window hidden, and the icon shows whether you are on air
- [x] **Global Mute Shortcut** - Ctrl+Alt+M or keys of your choice, from anywhere in Windows
- [x] **Runs Unelevated** - Administrator rights are asked for only to install the virtual microphone

**Planned improvements**
- [ ] **Microsoft-signed Driver** - Ship the bundled driver through the attestation portal so it installs on any machine

*Suggestions?* [Open an Issue](https://github.com/m-o-z-z-i-x/DEVOID/issues/new) to discuss new features!

---

## 🤝 Contribution

Contributions are welcome! Here's how to help improve the project

- **Fork the repository**
- **Create a feature branch**
  ```bash
  git checkout -b feature/your-feature-name
  ```
- **Commit your changes**
  ```bash
  git commit -m "[FEAT]: your feature description"
  ```
- **Push to your fork**
  ```bash
  git push origin feature/your-feature-name
  ```
- **Open a Pull Request** to the main branch of this repository

---

## 🔗 Acknowledgments

This project would not be possible without these amazing open-source contributions

- **[RNNoise](https://github.com/xiph/rnnoise)** by Xiph.Org / Jean-Marc Valin — realtime recurrent-network noise suppression, used via [pyrnnoise](https://pypi.org/project/pyrnnoise/) (Apache-2.0/BSD)
- **[DPDFNet](https://github.com/ceva-ip/DPDFNet)** by Ceva — causal 48 kHz speech enhancement model, the main denoiser (Apache-2.0)
- **[BBWENet](https://gitlab.xiph.org/xiph/opus)** by the Opus authors — speech bandwidth extension, restores the highs (BSD, bundled in `res/bbwenet/`)
- **[ONNX Runtime](https://onnxruntime.ai/)** by Microsoft — runs DPDFNet on the CPU (MIT)
- **[Virtual Audio Driver](https://github.com/VirtualDrivers/Virtual-Audio-Driver)** by MikeTheTech — the signed virtual audio device bundled in `drivers/` and installed on demand
- **[VB-CABLE](https://vb-audio.com/Cable/)** by VB-Audio — the virtual cable to fall back on where the bundled driver is refused
- **[PyQt5](https://www.riverbankcomputing.com/software/pyqt/)**, **[sounddevice](https://python-sounddevice.readthedocs.io/)** with PortAudio, **[NumPy](https://numpy.org/)** and **[SciPy](https://scipy.org/)** — the interface, the audio streams and the signal processing
- **[Nuitka](https://nuitka.net/)** — the portable executable

---

## 📈 Repo Activity

<img src="https://repobeats.axiom.co/api/embed/b4574977010208fda05b2a0bcab011f41876c3c4.svg" width="100%" alt="Repobeats analytics image">

---

## 🙏 Support

> ⭐ **Love this project? Give it a star!**

If you find this tool helpful and want to support its development — consider buying me a coffee!

<p align="left">
  <a href="https://yoomoney.ru/to/4100118628464111" target="_blank">
    <img src="https://raw.githubusercontent.com/m-o-z-z-i-x/m-o-z-z-i-x/main/res/logos/yoomoney.jpg" width="150px" alt="YooMoney">
  </a>
  <a href="https://boosty.to/m-o-z-z-i-x/donate" target="_blank">
    <img src="https://raw.githubusercontent.com/m-o-z-z-i-x/m-o-z-z-i-x/main/res/logos/boosty.png" width="150px" alt="Boosty">
  </a>
  <br><br>
  <b>BTC:</b>
  <blockquote>bc1qunr4lkes5xdanln8j5l0gm6e7x0kfw2e6z4yve</blockquote>

  <b>TON:</b>
  <blockquote>UQBZVRZFeZI4CepVq_OF5_KiQ_oo62SzmWlGvppfGuyRqUSE</blockquote>

  <b>XMR:</b>
  <blockquote>89vPf9GUBdFXmpEhFiBSiQMQbAeWZYCGDZBfr6e45zpNVUQ8cMnYFc8ct5FH3TJvftSbKTgkHzkiPB9QoYKhNhBdLeWvesC</blockquote>

  <b>USDT (TRC20):</b>
  <blockquote>TCKL4YBLAFEHFesUuGBiB85aywNE38zVSQ</blockquote>
</p>

---

## 📬 Contacts

All my contact links are available [here](https://github.com/m-o-z-z-i-x/m-o-z-z-i-x?tab=readme-ov-file#-contacts)

---

## 📝 License

This project is licensed under the [MIT License](./LICENSE)