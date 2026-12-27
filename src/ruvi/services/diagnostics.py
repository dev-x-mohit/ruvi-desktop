"""Read-only system and capability diagnostics for RŪVI."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from ruvi.settings import user_data_dir


@dataclass
class SystemDiagnostics:
    """Snapshot of detected runtime capabilities on this Linux machine."""

    session_type: str
    desktop: str
    has_parecord: bool
    has_paplay: bool
    has_wpctl: bool
    has_pactl: bool
    has_playerctl: bool
    has_spd_say: bool
    vosk_model_path: Path | None
    piper_model_path: Path | None


def _is_vosk_model_dir(path: Path) -> bool:
    return path.is_dir() and (
        (path / "am" / "final.mdl").exists() or (path / "conf" / "mfcc.conf").exists()
    )


def find_vosk_model() -> Path | None:
    """Locate an installed Vosk model in ~/.local/share/ruvi/models/vosk.

    Prefers larger / regional models over the default small US model when multiple are present.
    """
    base = user_data_dir() / "models" / "vosk"
    if not base.is_dir():
        return None
    candidates = [child for child in sorted(base.iterdir()) if _is_vosk_model_dir(child)]
    if not candidates:
        return None
    preferred_prefixes = (
        "vosk-model-en-in",
        "vosk-model-en-us-0.22",
        "vosk-model-small-en-in",
        "vosk-model-small-en-us",
    )
    for prefix in preferred_prefixes:
        for child in candidates:
            if child.name.startswith(prefix):
                return child
    return candidates[0]


def find_piper_model() -> Path | None:
    """Locate an installed Piper .onnx voice model in ~/.local/share/ruvi/models/piper."""
    base = user_data_dir() / "models" / "piper"
    if not base.is_dir():
        return None
    for child in sorted(base.glob("*.onnx")):
        if child.is_file():
            return child
    return None


def collect_diagnostics() -> SystemDiagnostics:
    """Collect real runtime capabilities without modifying system state."""
    return SystemDiagnostics(
        session_type=os.environ.get("XDG_SESSION_TYPE", "unknown"),
        desktop=os.environ.get("XDG_CURRENT_DESKTOP", "unknown"),
        has_parecord=shutil.which("parecord") is not None,
        has_paplay=shutil.which("paplay") is not None,
        has_wpctl=shutil.which("wpctl") is not None,
        has_pactl=shutil.which("pactl") is not None,
        has_playerctl=shutil.which("playerctl") is not None,
        has_spd_say=shutil.which("spd-say") is not None,
        vosk_model_path=find_vosk_model(),
        piper_model_path=find_piper_model(),
    )
