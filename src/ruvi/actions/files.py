"""Narrowly scoped, validated local file and directory actions within $HOME."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from ruvi.actions.registry import ActionResult

_BLOCKED_NAMES = {".ssh", ".gnupg", ".env", "cookies", "id_rsa", "id_ed25519", "shadow", "passwd"}
_READABLE_EXTS = {".txt", ".md", ".log", ".json", ".toml", ".yaml", ".yml", ".csv"}


def _resolve_safe_home_path(raw_path: str) -> Path | None:
    """Resolve path strictly inside the user's home directory, rejecting sensitive paths."""
    home = Path.home().resolve()
    text = raw_path.strip()
    if not text:
        return home
    if text.startswith("~"):
        candidate = Path(text).expanduser()
    elif Path(text).is_absolute():
        candidate = Path(text)
    else:
        candidate = home / text

    try:
        resolved = candidate.resolve()
    except OSError:
        return None

    if resolved != home and home not in resolved.parents:
        return None
    if any(part.lower() in _BLOCKED_NAMES for part in resolved.parts):
        return None
    return resolved


def handle_list_directory(args: dict[str, Any]) -> ActionResult:
    raw = str(args.get("path", "~") or "~")
    target = _resolve_safe_home_path(raw)
    if target is None:
        return ActionResult(False, "Access is restricted to non-sensitive directories in your home folder.", error_code="forbidden_path")
    if not target.is_dir():
        return ActionResult(False, f"Directory not found: {target}", error_code="not_found")

    try:
        entries = sorted(
            (p.name + ("/" if p.is_dir() else "") for p in target.iterdir() if not p.name.startswith(".")),
            key=str.lower,
        )
    except OSError as exc:
        return ActionResult(False, f"Could not list directory: {exc}", error_code="io_error")

    if not entries:
        return ActionResult(True, f"{target.name or 'Home'} is empty.")
    shown = entries[:20]
    suffix = f" (and {len(entries) - 20} more)" if len(entries) > 20 else ""
    return ActionResult(
        True,
        f"In {target.name or 'Home'}: {', '.join(shown)}{suffix}.",
        data={"path": str(target), "entries": shown},
    )


def handle_read_text_file(args: dict[str, Any]) -> ActionResult:
    raw = str(args.get("path", "")).strip()
    if not raw:
        return ActionResult(False, "Please specify a file path to read.", error_code="missing_arg")
    target = _resolve_safe_home_path(raw)
    if target is None:
        return ActionResult(False, "That file path is outside the allowed home directories or protected.", error_code="forbidden_path")
    if not target.is_file():
        return ActionResult(False, f"File not found: {target}", error_code="not_found")
    if target.suffix.lower() not in _READABLE_EXTS:
        return ActionResult(False, f"Only plain text files ({', '.join(sorted(_READABLE_EXTS))}) can be read.", error_code="unsupported_type")

    try:
        content = target.read_text(encoding="utf-8", errors="replace")[:4000]
    except OSError as exc:
        return ActionResult(False, f"Could not read file: {exc}", error_code="io_error")

    preview = content.strip() or "(empty file)"
    return ActionResult(True, f"{target.name}:\n{preview[:600]}", data={"path": str(target)})


def handle_open_file(args: dict[str, Any]) -> ActionResult:
    raw = str(args.get("path", "")).strip()
    if not raw:
        return ActionResult(False, "Please specify a file or folder to open.", error_code="missing_arg")
    target = _resolve_safe_home_path(raw)
    if target is None:
        return ActionResult(False, "That path is restricted.", error_code="forbidden_path")
    if not target.exists():
        return ActionResult(False, f"Path not found: {target}", error_code="not_found")

    try:
        subprocess.Popen(
            ["xdg-open", str(target)],
            start_new_session=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return ActionResult(True, f"Opened {target.name}.", data={"path": str(target)})
    except OSError as exc:
        return ActionResult(False, f"Failed to open {target.name}: {exc}", error_code="launch_failed")
