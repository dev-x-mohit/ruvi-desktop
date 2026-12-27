# RŪVI Architecture

## Component Flow

1. **EventBus (`src/ruvi/services/event_bus.py`)** decouples background audio/speech threads from the Qt UI thread using Qt signals (`state_changed`, `mic_energy`, `tts_energy`, `transcript_message`, `confirmation_requested`).
2. **Audio Input (`src/ruvi/audio/input.py`)** spawns `parecord --rate=16000 --channels=1 --format=s16le --raw --latency-msec=50` and reads unbuffered 50 ms chunks via `os.read()`, emitting real-time RMS energy to `LunarRabbitWidget`.
3. **Speech Recognition (`src/ruvi/audio/speech.py`)** lazily loads `vosk.Model` from `~/.local/share/ruvi/models/vosk/` on a background thread and emits `transcription_ready(str)`.
4. **Assistant Engine (`src/ruvi/assistant/engine.py`)** parses deterministic intents (`intents.py`), checks `PermissionLevel` and confirmation rules (`permissions.py`), and executes only registered handlers in `ActionRegistry` (`actions/registry.py`). Optional local Ollama chat is disabled by default.
5. **Speech Output (`src/ruvi/audio/output.py`)** synthesizes WAV audio with `piper_tts.PiperVoice` (or falls back to `spd-say`), plays via `paplay`, and emits real-time RMS energy synchronized with playback elapsed time.
6. **Settings (`src/ruvi/settings.py`)** merges `config/default.toml` with `~/.config/ruvi/settings.toml`, clamping out-of-range values and falling back safely on corrupt TOML.
