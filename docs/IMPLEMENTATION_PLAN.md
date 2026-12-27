# RŪVI Implementation Plan

## Phase 1 — Project Scaffold & Application Shell
- **Files:** `pyproject.toml`, `requirements.txt`, `app.py`, `config/default.toml`, `src/ruvi/__init__.py`, `src/ruvi/application.py`, `src/ruvi/settings.py`, `src/ruvi/services/event_bus.py`, `src/ruvi/services/diagnostics.py`, `src/ruvi/ui/theme.py`, `src/ruvi/ui/main_window.py`, `src/ruvi/ui/companion.py`, `src/ruvi/ui/transcript.py`, `src/ruvi/ui/controls.py`.
- **Dependencies:** `PySide6`, `numpy` (in Python 3.11 `.venv`).
- **Acceptance Criteria:** App launches on COSMIC Wayland, renders 440×580 floating dark liquid-chrome window, procedural lunar-rabbit avatar animates smoothly across all 7 states (`idle`, `listening`, `thinking`, `speaking`, `success`, `error`, `paused`), window moves/resizes/closes cleanly.

## Phase 2 — Real Microphone Input & STT
- **Files:** `src/ruvi/audio/input.py`, `src/ruvi/audio/speech.py`.
- **Dependencies:** `vosk`, `parecord` / `pw-record` + `pactl` device discovery.
- **Acceptance Criteria:** Real PipeWire microphone detection, push-to-talk capture with live RMS energy driving avatar `listening` state, cancellation stops recording & releases mic immediately, offline Vosk transcription displays real recognized text in transcript.

## Phase 3 — Local TTS Voice Output
- **Files:** `src/ruvi/audio/output.py`.
- **Dependencies:** `piper-tts` (with `spd-say` fallback), `paplay` / `pw-play`.
- **Acceptance Criteria:** Spoken response plays audibly, avatar `speaking` state & waveform pulse in sync with actual audio playback energy, mute/volume/stop-speech controls work, TTS failure falls back gracefully to text.

## Phase 4 — Assistant Engine & Safe Desktop Actions
- **Files:** `src/ruvi/assistant/engine.py`, `src/ruvi/assistant/intents.py`, `src/ruvi/assistant/permissions.py`, `src/ruvi/assistant/conversation.py`, `src/ruvi/actions/registry.py`, `src/ruvi/actions/system_info.py`, `src/ruvi/actions/applications.py`, `src/ruvi/actions/media.py`.
- **Acceptance Criteria:** Deterministic intent parser handles time, date, battery, CPU/RAM, app discovery & launch, volume/mute, media play/pause, stop speech, settings, clear chat. Explicit confirmation workflow for risky/state-changing actions. No shell injection (`shell=False` always). Optional Ollama integration if local server is running.

## Phase 5 — Settings, Privacy Controls & Polish
- **Files:** `src/ruvi/ui/settings_dialog.py`, `assets/icons/`, `scripts/run.sh`, `scripts/check.sh`, `scripts/install-user.sh`.
- **Acceptance Criteria:** Persistent TOML settings in `~/.config/ruvi/settings.toml`, privacy controls (history toggle, clear conversation, audio retention = none by default), reduced-motion support, refined motion curves and hover/focus states.

## Phase 6 — QA, Performance & Documentation
- **Files:** `tests/test_intents.py`, `tests/test_permissions.py`, `tests/test_actions.py`, `tests/test_settings.py`, `docs/ARCHITECTURE.md`, `docs/TROUBLESHOOTING.md`, `README.md`.
- **Test Commands:** `.venv/bin/pytest -v`, `./scripts/check.sh`, live GUI & audio verification.
- **Unresolved Risks:**
  - COSMIC Wayland global shortcut registration is not exposed via X11; mitigated via in-app shortcuts and documented COSMIC Settings binding.
  - `PySide6` translucent frameless window behavior on COSMIC Wayland will be tested live and fall back to a solid/rounded dark surface if compositor alpha is unsupported.
