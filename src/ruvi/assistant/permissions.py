"""Permission checking and action-bound confirmation workflow."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from ruvi.actions.registry import ActionSpec, PermissionLevel
from ruvi.settings import RuviSettings


@dataclass
class PendingConfirmation:
    """A specific pending action awaiting explicit user approval."""

    confirmation_id: str
    action_id: str
    args: dict[str, Any]
    title: str
    details: str


def needs_confirmation(spec: ActionSpec, settings: RuviSettings) -> bool:
    """Determine whether an ActionSpec requires user confirmation."""
    if spec.permission == PermissionLevel.READ_ONLY:
        return False
    if spec.permission == PermissionLevel.LAUNCH_APP:
        return settings.confirm_app_launch or spec.requires_confirmation
    if spec.permission in (PermissionLevel.MEDIA_CONTROL, PermissionLevel.SYSTEM_CHANGE):
        return settings.confirm_system_changes and spec.requires_confirmation
    return True


def create_pending_confirmation(spec: ActionSpec, args: dict[str, Any]) -> PendingConfirmation:
    """Create a confirmation bound strictly to this action_id and args."""
    cid = uuid.uuid4().hex[:10]
    if spec.action_id == "apps.launch":
        app_name = args.get("app_name", "application")
        details = f"Launch '{app_name}' as a desktop application."
    elif spec.action_id == "media.volume":
        direction = args.get("direction", "adjust")
        details = f"Change system audio volume ({direction})."
    elif spec.action_id == "media.mute":
        muted = args.get("muted", True)
        details = "Mute system audio output." if muted else "Unmute system audio output."
    else:
        details = spec.description

    return PendingConfirmation(
        confirmation_id=cid,
        action_id=spec.action_id,
        args=dict(args),
        title=spec.description,
        details=details,
    )
