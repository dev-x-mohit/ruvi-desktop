# RŪVI Environment Report

**Inspected:** 2026-12-27  
**Target Host:** Dell Latitude 5410 (16 GB RAM, Intel integrated graphics)

---

## 1. Operating System & Desktop Session

- **OS:** Pop!_OS 26.04 LTS (`resolute`, Ubuntu-based)
- **Kernel:** `Linux 7.2.15-76070215-generic x86_64`
- **Session Type:** `wayland` (`WAYLAND_DISPLAY=wayland-1`, `DISPLAY=` unset in pure Wayland env)
- **Desktop Environment:** `COSMIC` (`XDG_CURRENT_DESKTOP=COSMIC`)
- **Disk Space:** 192 GB available on `/dev/nvme0n1p3` (226 GB total)
- **Memory:** 15 GiB total RAM (~9.3 GiB available at inspection)

## 2. Runtimes & Tooling

- **System Python:** Python 3.14.4 (`/usr/bin/python3`)
- **`uv` Python Manager:** `/home/devxmohit/.local/bin/uv`
- **Available Python 3.11 via `uv`:** `cpython-3.11.18-linux-x86_64-gnu` (preferred for `.venv` due to broad prebuilt wheel compatibility for `PySide6`, `vosk`, `onnxruntime`/`piper-tts`, `numpy`)
- **Node.js / npm:** v24.24.0
- **Git:** `/usr/bin/git`
- **Installed Qt6 System Libraries:** `libqt6core6t64`, `libqt6gui6`, `libqt6widgets6`, `libqt6svg6`, `libqt6waylandclient6`, `libqt6wlshellintegration6` (6.10.2)
- **Installed Fonts:** `Cormorant Garamond` (display serif), `Fira Sans` (UI sans-serif), `Fira Mono` (monospace), `DejaVu Sans` / `DejaVu Sans Mono`

## 3. Audio Backend & Devices

- **Audio Server:** PipeWire `1.6.11` with WirePlumber (`1.6.11`) and PulseAudio compatibility
- **Default Output Sink:** `Built-in Audio Analog Stereo` (`alsa_output.pci-0000_00_1f.3.analog-stereo`, `s32le 2ch 48000Hz`)
- **Default Input Source:** `Built-in Audio Analog Stereo` (`alsa_input.pci-0000_00_1f.3.analog-stereo`, `s32le 2ch 48000Hz`)
- **Hardware Capture Card:** `HDA Intel PCH` (`ALC3204 Analog`, `hw:0,0`)
- **CLI Audio Tools:** `pw-cli`, `wpctl`, `pactl`, `pw-record`, `pw-play`, `parecord`, `paplay`, `arecord`, `aplay`, `ffmpeg`, `playerctl`
- **Note:** `libportaudio2` system package is not installed; therefore, `parecord` / `pw-record` subprocess streaming (or `sounddevice` if PortAudio is present) provides reliable zero-privilege PipeWire capture without requiring `sudo apt install`.

## 4. Speech Recognition & TTS Options

- **Local Speech-to-Text (STT):**
  - `vosk` (Python wheel + lightweight `vosk-model-small-en-us-0.15`, ~40 MB download, ~150 MB RAM, fast CPU inference on Latitude 5410).
  - Model stored in `~/.local/share/ruvi/models/vosk/` (outside source control).
- **Local Text-to-Speech (TTS):**
  - Installed system packages: `speech-dispatcher` (`0.12.1`), `spd-say`, `libespeak-ng1` (`1.52.0`). (`espeak-ng` CLI binary not in PATH, `piper` not installed globally).
  - Primary Python target: `piper-tts` (neural local voice, ONNX CPU inference) via `.venv`, with `spd-say` (`speech-dispatcher` -> `espeak-ng`) as automatic zero-dependency fallback.

## 5. Desktop Integration & Wayland/COSMIC Constraints

- **Application Discovery:** `.desktop` files in `/usr/share/applications` and `~/.local/share/applications` (e.g., `firefox`, `brave-browser`, `cosmic-files`, `cosmic-edit`, `cosmic-term`).
- **Media Control:** `playerctl` (MPRIS D-Bus) installed.
- **Volume Control:** `wpctl` and `pactl` installed and verified against PipeWire.
- **Power / System Info:** `/sys/class/power_supply/BAT0` and `psutil` available.
- **Wayland Restrictions (COSMIC):**
  1. **No X11 global keyhooks:** Libraries like `pynput` or `keyboard` do not capture global hotkeys on pure Wayland. RŪVI will provide an in-app shortcut (`Ctrl+Space` / `Space` / `Esc`) and document manual COSMIC Settings custom shortcut setup (`ruvi-desktop` launch/toggle).
  2. **Window positioning & always-on-top:** Wayland clients cannot arbitrarily position themselves globally or force always-on-top without compositor cooperation. RŪVI will use standard Wayland top-level windows with translucent/dark-glass styling tested on COSMIC.
  3. **System tray:** Qt `QSystemTrayIcon` works when StatusNotifierItem (SNI) is supported by the panel/Waybar; RŪVI will check `QSystemTrayIcon.isSystemTrayAvailable()` and fall back cleanly to normal minimize/close behavior if unavailable.
  4. **Click-through:** Not reliably supported across Wayland compositors without layer-shell protocols; omitted in v1.

## 6. Recommended Implementation

- **Language & UI:** Python 3.11 (via `uv` `.venv`) + **PySide6** (`QPainter` procedural vector lunar-rabbit avatar + dark liquid-chrome QSS styling).
- **Audio Capture:** `parecord` (`16000 Hz`, `s16le`, `mono`) streaming into a background worker with real-time RMS energy calculation for avatar reactivity.
- **STT:** `vosk` offline recognition with lazy model loading and explicit user download/setup support.
- **TTS:** `piper-tts` (neural offline voice) with `spd-say` fallback, playing WAV output via `paplay` / `pw-play` while streaming RMS energy to the avatar's Speaking state.
- **Assistant & Actions:** Deterministic intent parser + validated `ActionRegistry` (no `eval`, no shell string interpolation, explicit confirmation workflow for state-changing actions), plus optional Ollama local LLM support if installed.
