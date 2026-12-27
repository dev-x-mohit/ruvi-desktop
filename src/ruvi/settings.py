"""Persistent user settings with safe defaults and validation."""

from __future__ import annotations

import copy
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import tomli_w

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "default.toml"


def user_config_dir() -> Path:
    """Return the XDG user config directory for RŪVI."""
    return Path.home() / ".config" / "ruvi"


def user_data_dir() -> Path:
    """Return the XDG user data directory for RŪVI (models, optional history)."""
    return Path.home() / ".local" / "share" / "ruvi"


def default_settings_dict() -> dict[str, Any]:
    """Load the repository default TOML configuration."""
    if DEFAULT_CONFIG_PATH.is_file():
        with DEFAULT_CONFIG_PATH.open("rb") as f:
            return tomllib.load(f)
    return {
        "appearance": {
            "theme": "lunar_chrome",
            "accent": "cyan",
            "animation_intensity": 1.0,
            "reduced_motion": False,
            "window_width": 440,
            "window_height": 580,
        },
        "voice": {
            "enabled": True,
            "volume": 0.85,
            "tts_engine": "auto",
            "stt_engine": "vosk",
            "mic_device": "default",
            "max_record_seconds": 15,
        },
        "privacy": {
            "wake_word_enabled": False,
            "save_history": False,
            "audio_retention": "none",
            "ollama_enabled": False,
            "ollama_model": "qwen2.5:1.5b",
            "ollama_url": "http://127.0.0.1:11434",
        },
        "behavior": {
            "start_minimized": False,
            "start_on_login": False,
            "confirm_app_launch": False,
            "confirm_system_changes": True,
        },
    }


def _clamp_float(val: Any, low: float, high: float, default: float) -> float:
    try:
        num = float(val)
        return max(low, min(high, num))
    except (TypeError, ValueError):
        return default


def _clamp_int(val: Any, low: int, high: int, default: int) -> int:
    try:
        num = int(val)
        return max(low, min(high, num))
    except (TypeError, ValueError):
        return default


def _as_bool(val: Any, default: bool) -> bool:
    if isinstance(val, bool):
        return val
    return default


def _as_choice(val: Any, choices: tuple[str, ...], default: str) -> str:
    if isinstance(val, str) and val in choices:
        return val
    return default


@dataclass
class RuviSettings:
    """Validated settings model for RŪVI."""

    accent: str = "cyan"
    animation_intensity: float = 1.0
    reduced_motion: bool = False
    window_width: int = 440
    window_height: int = 580

    voice_enabled: bool = True
    volume: float = 0.85
    tts_engine: str = "auto"
    stt_engine: str = "vosk"
    mic_device: str = "default"
    max_record_seconds: int = 15

    wake_word_enabled: bool = False
    wake_word_model_path: str = ""
    wake_word_threshold: float = 0.55
    wake_word_cooldown_sec: float = 2.5
    save_history: bool = False
    audio_retention: str = "none"
    ollama_enabled: bool = False
    ollama_model: str = "qwen2.5:1.5b"
    ollama_url: str = "http://127.0.0.1:11434"
    ai_provider: str = "ollama"
    intelligence_mode: str = "local"
    research_enabled: bool = False
    confirm_remote_escalation: bool = True
    remote_enabled: bool = False
    remote_endpoint: str = ""
    remote_model: str = ""
    max_context_turns: int = 12
    persistent_memory_enabled: bool = False

    start_minimized: bool = False
    start_on_login: bool = False
    confirm_app_launch: bool = False
    confirm_system_changes: bool = True
    verbosity: str = "concise"
    log_level: str = "warning"

    extra: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> RuviSettings:
        """Build validated settings from a raw TOML dictionary."""
        app = raw.get("appearance", {}) if isinstance(raw.get("appearance"), dict) else {}
        voice = raw.get("voice", {}) if isinstance(raw.get("voice"), dict) else {}
        priv = raw.get("privacy", {}) if isinstance(raw.get("privacy"), dict) else {}
        beh = raw.get("behavior", {}) if isinstance(raw.get("behavior"), dict) else {}

        return cls(
            accent=_as_choice(app.get("accent"), ("lavender", "lilac", "rose", "silver", "cyan"), "lavender"),
            animation_intensity=_clamp_float(app.get("animation_intensity"), 0.0, 1.0, 1.0),
            reduced_motion=_as_bool(app.get("reduced_motion"), False),
            window_width=_clamp_int(app.get("window_width"), 360, 960, 440),
            window_height=_clamp_int(app.get("window_height"), 460, 1100, 580),
            voice_enabled=_as_bool(voice.get("enabled"), True),
            volume=_clamp_float(voice.get("volume"), 0.0, 1.0, 0.85),
            tts_engine=_as_choice(voice.get("tts_engine"), ("auto", "piper", "spd-say"), "auto"),
            stt_engine=_as_choice(voice.get("stt_engine"), ("vosk",), "vosk"),
            mic_device=str(voice.get("mic_device") or "default"),
            max_record_seconds=_clamp_int(voice.get("max_record_seconds"), 3, 45, 15),
            wake_word_enabled=_as_bool(priv.get("wake_word_enabled"), False),
            wake_word_model_path=str(priv.get("wake_word_model_path") or ""),
            wake_word_threshold=_clamp_float(priv.get("wake_word_threshold"), 0.1, 0.99, 0.55),
            wake_word_cooldown_sec=_clamp_float(priv.get("wake_word_cooldown_sec"), 0.5, 15.0, 2.5),
            save_history=_as_bool(priv.get("save_history"), False),
            audio_retention=_as_choice(priv.get("audio_retention"), ("none",), "none"),
            ollama_enabled=_as_bool(priv.get("ollama_enabled"), False),
            ollama_model=str(priv.get("ollama_model") or "qwen2.5:1.5b"),
            ollama_url=str(priv.get("ollama_url") or "http://127.0.0.1:11434"),
            ai_provider=_as_choice(priv.get("ai_provider"), ("ollama", "remote", "none"), "ollama"),
            intelligence_mode=_as_choice(priv.get("intelligence_mode"), ("local", "auto", "advanced"), "local"),
            research_enabled=_as_bool(priv.get("research_enabled"), False),
            confirm_remote_escalation=_as_bool(priv.get("confirm_remote_escalation"), True),
            remote_enabled=_as_bool(priv.get("remote_enabled"), False),
            remote_endpoint=str(priv.get("remote_endpoint") or ""),
            remote_model=str(priv.get("remote_model") or ""),
            max_context_turns=_clamp_int(priv.get("max_context_turns"), 2, 30, 12),
            persistent_memory_enabled=_as_bool(priv.get("persistent_memory_enabled"), False),
            start_minimized=_as_bool(beh.get("start_minimized"), False),
            start_on_login=_as_bool(beh.get("start_on_login"), False),
            confirm_app_launch=_as_bool(beh.get("confirm_app_launch"), False),
            confirm_system_changes=_as_bool(beh.get("confirm_system_changes"), True),
            verbosity=_as_choice(beh.get("verbosity"), ("concise", "detailed"), "concise"),
            log_level=_as_choice(beh.get("log_level"), ("warning", "info"), "warning"),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize settings to a nested dictionary suitable for TOML."""
        return {
            "appearance": {
                "theme": "lunar_chrome",
                "accent": self.accent,
                "animation_intensity": round(self.animation_intensity, 2),
                "reduced_motion": self.reduced_motion,
                "window_width": self.window_width,
                "window_height": self.window_height,
            },
            "voice": {
                "enabled": self.voice_enabled,
                "volume": round(self.volume, 2),
                "tts_engine": self.tts_engine,
                "stt_engine": self.stt_engine,
                "mic_device": self.mic_device,
                "max_record_seconds": self.max_record_seconds,
            },
            "privacy": {
                "wake_word_enabled": self.wake_word_enabled,
                "wake_word_model_path": self.wake_word_model_path,
                "wake_word_threshold": round(self.wake_word_threshold, 2),
                "wake_word_cooldown_sec": round(self.wake_word_cooldown_sec, 1),
                "save_history": self.save_history,
                "audio_retention": self.audio_retention,
                "ollama_enabled": self.ollama_enabled,
                "ollama_model": self.ollama_model,
                "ollama_url": self.ollama_url,
                "ai_provider": self.ai_provider,
                "intelligence_mode": self.intelligence_mode,
                "research_enabled": self.research_enabled,
                "confirm_remote_escalation": self.confirm_remote_escalation,
                "remote_enabled": self.remote_enabled,
                "remote_endpoint": self.remote_endpoint,
                "remote_model": self.remote_model,
                "max_context_turns": self.max_context_turns,
                "persistent_memory_enabled": self.persistent_memory_enabled,
            },
            "behavior": {
                "start_minimized": self.start_minimized,
                "start_on_login": self.start_on_login,
                "confirm_app_launch": self.confirm_app_launch,
                "confirm_system_changes": self.confirm_system_changes,
                "verbosity": self.verbosity,
                "log_level": self.log_level,
            },
        }


class SettingsManager:
    """Loads, validates, and persists user settings in ~/.config/ruvi/settings.toml."""

    def __init__(self, config_path: Path | None = None) -> None:
        self.config_path = config_path or (user_config_dir() / "settings.toml")
        self.settings = self.load()

    def load(self) -> RuviSettings:
        """Load defaults merged with user overrides; fall back safely on corruption."""
        merged = copy.deepcopy(default_settings_dict())
        if self.config_path.is_file():
            try:
                with self.config_path.open("rb") as f:
                    user_data = tomllib.load(f)
                for section, values in user_data.items():
                    if isinstance(values, dict) and isinstance(merged.get(section), dict):
                        merged[section].update(values)
                    elif isinstance(values, dict):
                        merged[section] = values
            except (OSError, tomllib.TOMLDecodeError):
                # Corrupt user config must never crash startup; fall back to defaults.
                return RuviSettings.from_dict(merged)
        return RuviSettings.from_dict(merged)

    def save(self, settings: RuviSettings | None = None) -> None:
        """Persist settings to the user configuration file."""
        if settings is not None:
            self.settings = settings
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        with self.config_path.open("wb") as f:
            tomli_w.dump(self.settings.to_dict(), f)
