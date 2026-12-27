"""System audio and MPRIS media controls via wpctl/pactl and playerctl."""

from __future__ import annotations

import shutil
import subprocess
from typing import Any

from ruvi.actions.registry import ActionResult


def handle_set_mute(args: dict[str, Any]) -> ActionResult:
    muted = bool(args.get("muted", True))
    flag = "1" if muted else "0"
    if shutil.which("wpctl") is not None:
        proc = subprocess.run(
            ["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", flag],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        if proc.returncode == 0:
            return ActionResult(True, "System audio muted." if muted else "System audio unmuted.")
        return ActionResult(False, f"Audio control failed: {proc.stderr.strip()}")
    if shutil.which("pactl") is not None:
        proc = subprocess.run(
            ["pactl", "set-sink-mute", "@DEFAULT_SINK@", flag],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        if proc.returncode == 0:
            return ActionResult(True, "System audio muted." if muted else "System audio unmuted.")
        return ActionResult(False, f"Audio control failed: {proc.stderr.strip()}")
    return ActionResult(False, "Neither wpctl nor pactl is available for system audio control.")


def handle_adjust_volume(args: dict[str, Any]) -> ActionResult:
    direction = str(args.get("direction", "up")).lower()
    if direction not in ("up", "down", "set"):
        return ActionResult(False, "Invalid volume direction.")

    if shutil.which("wpctl") is None:
        return ActionResult(False, "wpctl is not available for system volume control.")

    if direction == "set":
        level = max(0, min(100, int(args.get("level", 50))))
        spec = f"{level / 100.0:.2f}"
        msg = f"System volume set to {level}%."
    elif direction == "up":
        spec = "10%+"
        msg = "Increased system volume."
    else:
        spec = "10%-"
        msg = "Decreased system volume."

    proc = subprocess.run(
        ["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", spec, "--limit", "1.0"],
        capture_output=True,
        text=True,
        timeout=3,
        check=False,
    )
    if proc.returncode == 0:
        return ActionResult(True, msg)
    return ActionResult(False, f"Could not adjust volume: {proc.stderr.strip()}")


def handle_media_play_pause(_: dict[str, Any]) -> ActionResult:
    if shutil.which("playerctl") is None:
        return ActionResult(False, "playerctl is not installed for media control.")
    proc = subprocess.run(
        ["playerctl", "play-pause"],
        capture_output=True,
        text=True,
        timeout=3,
        check=False,
    )
    if proc.returncode == 0:
        return ActionResult(True, "Toggled media playback.")
    err = proc.stderr.strip() or "No active media player found."
    return ActionResult(False, err)
