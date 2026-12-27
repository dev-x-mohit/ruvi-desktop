"""Application-wide Qt signal bus for RŪVI state and media events."""

from __future__ import annotations

from enum import Enum
from PySide6.QtCore import QObject, Signal


class CompanionState(str, Enum):
    """Visual and behavioral states of the RŪVI companion."""

    IDLE = "idle"
    LISTENING = "listening"
    TRANSCRIBING = "transcribing"
    THINKING = "thinking"
    SPEAKING = "speaking"
    CANCELLING = "cancelling"
    SUCCESS = "success"
    ERROR = "error"
    PAUSED = "paused"


class EventBus(QObject):
    """Centralized signal hub connecting UI, audio workers, and assistant engine."""

    state_changed = Signal(str, str)          # (state_value, status_label)
    mic_energy = Signal(float)                # 0.0 .. 1.0 RMS level
    tts_energy = Signal(float)                # 0.0 .. 1.0 playback RMS level
    transcript_message = Signal(str, str)     # (role: "user"|"assistant"|"system", text)
    stt_partial = Signal(str)                 # live/interim recognition text
    stt_result = Signal(str)                  # final recognized text
    error_reported = Signal(str)              # human-readable error message
    confirmation_requested = Signal(str, str, str)  # (action_id, title, details)
    confirmation_cleared = Signal()
    settings_updated = Signal()
