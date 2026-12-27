# RŪVI Execution Report

## Summary
RŪVI is a local-first, voice-controlled Linux desktop companion running on Pop!_OS 26.04 LTS (COSMIC Wayland) with PySide6, Vosk offline STT, Piper neural TTS, local Ollama (`qwen2.5:1.5b`), and a multi-provider Intelligence Bridge (`LOCAL` / `AUTO` / `ADVANCED`).

## Multi-Provider Intelligence Bridge & Antigravity Investigation
- **Antigravity Runtime Check:** Inspected `antigravity` and `agy` executables; neither is present in `PATH`, and no supported headless programmatic agent API exists. `AntigravityAdapter` (`src/ruvi/assistant/providers.py`) reports `available=False` honestly, and complex coding tasks produce a structured handoff without claiming files were modified.
- **Providers (`src/ruvi/assistant/providers.py`):**
  - `OllamaProvider` (`ollama`): local default at `127.0.0.1:11434` (`qwen2.5:1.5b`).
  - `OpenAICompatibleProvider` (`advanced`): opt-in remote provider (`RUVI_ADVANCED_API_KEY` env var).
  - `ResearchProvider` (`research`): opt-in DuckDuckGo Instant Answer lookup returning verified source URLs.
  - `AntigravityAdapter` (`antigravity`): truthfully unavailable headless adapter.
- **Routing (`src/ruvi/assistant/router.py`):** `IntelligenceRouter` enforces `LOCAL` (never calls remote), `AUTO` (local first, 1-step bounded escalation + research only when enabled, remote consent prompt via `ConfirmBanner`), and `ADVANCED` (explicit remote provider).

## Measured Performance (Intel Core i7-10610U, CPU-only)
- **Automated suite (`./scripts/check.sh`):** 52 / 52 passed.
- **Live solar-system benchmark:** `LOCAL` `7.56s` (`ollama`), `AUTO` `4.03s` (`ollama`), `ADVANCED` `0.00s` (honest unconfigured error).
- **GUI RSS:** ~121.7 MB (`wayland` platform); **Ollama idle RSS:** ~53.5–59.6 MB.
