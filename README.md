# RŪVI — Lunar Rabbit Desktop AI Companion

**RŪVI** (*Roo-vee*) is a free, open-source, voice-controlled Linux desktop companion built for Pop!_OS + COSMIC Wayland. It features a custom procedural Lunar Rabbit / Liquid Chrome interface in PySide6, real PipeWire microphone capture, offline Vosk speech recognition, local Piper neural text-to-speech, and a validated `ActionRegistry` for safe desktop control.

---

## Architecture

- **UI Shell (`src/ruvi/ui/`)**: PySide6 floating companion window (`440×580` default) with a custom `QPainter` procedural Lunar Rabbit avatar (`companion.py`), conversation transcript (`transcript.py`), controls & confirmation banner (`controls.py`), and tabbed settings (`settings_dialog.py`).
- **Audio & Speech (`src/ruvi/audio/`)**:
  - `input.py`: Push-to-talk PipeWire/PulseAudio capture via `parecord` (`16 kHz`, `s16le`, mono) with real-time RMS energy driving the avatar.
  - `speech.py`: Lazy-loaded offline Vosk recognizer running on a background worker thread.
  - `output.py`: Local Piper neural TTS (`piper-tts` + `paplay`) with `spd-say` fallback and playback-synchronized RMS energy.
- **Assistant & Actions (`src/ruvi/assistant/`, `src/ruvi/actions/`)**:
  - `intents.py`: Deterministic natural-language parser with unsafe-input and shell-metacharacter rejection.
  - `registry.py` & `permissions.py`: Validated `ActionRegistry` with action-bound confirmation requests.
  - `system_info.py`, `applications.py`, `media.py`: Read-only system metrics, `.desktop` app discovery (`shell=False`), and `wpctl`/`playerctl` controls.

## Requirements

- Linux with PipeWire/PulseAudio (`parecord`, `paplay`, `pactl`, `wpctl`)
- Python 3.11+ (managed via `uv` or standard `python3 -m venv`)
- Optional: `playerctl` (MPRIS media), `speech-dispatcher` (`spd-say` fallback)

## First-Time Setup

1. Create the Python 3.11 virtual environment:
   ```bash
   uv venv --python 3.11 .venv
   ```
2. Install Python dependencies:
   ```bash
   uv pip install --python .venv/bin/python -r requirements.txt
   ```
3. Download the offline speech recognition (Vosk) and neural voice (Piper) models (~100 MB total into `~/.local/share/ruvi/models/`):
   ```bash
   ./scripts/download-models.sh
   ```
4. (Optional) Install the user-level desktop launcher (`~/.local/share/applications/ruvi-desktop.desktop`):
   ```bash
   ./scripts/install-user.sh
   ```

## Running RŪVI

```bash
./scripts/run.sh
```

To enable local conversational AI (if using user-local Ollama):

```bash
OLLAMA_HOST=127.0.0.1:11434 ~/.local/bin/ollama serve &
```

Then enable **Local Ollama** in **Settings → Intelligence**.

In-app shortcuts:
- `Ctrl+Space` — Start / finish push-to-talk
- `Esc` — Stop recording, speech, or cancel pending action
- `Ctrl+,` — Open Settings

## Running Automated Tests

```bash
./scripts/check.sh
```

## Disabling Voice or Wake Word

- Click **Voice On / Muted** in the top bar, or open **Settings → Voice** and uncheck *Enable spoken responses (TTS)*.
- Wake-word detection is **disabled by default** (`wake_word_enabled = false`) and RŪVI never captures microphone audio unless you explicitly trigger push-to-talk.

## Troubleshooting

- **Microphone issues**: See [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md#microphone-issues).
- **Wayland / COSMIC shortcuts**: See [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md#wayland--cosmic-limitations).

## Uninstalling Safely

RŪVI does not modify `/etc`, shell startup files, or COSMIC configuration. To remove it completely:

```bash
rm -f ~/.local/share/applications/ruvi-desktop.desktop
rm -rf ~/.config/ruvi ~/.local/share/ruvi
rm -rf /path/to/ruvi-desktop
```
