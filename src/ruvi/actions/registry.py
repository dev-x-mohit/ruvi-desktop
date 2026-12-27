"""Validated ActionRegistry for safe, structured Linux desktop control."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable

logger = logging.getLogger("ruvi.actions.registry")


class PermissionLevel(str, Enum):
    """Risk classification for desktop actions."""

    READ_ONLY = "read_only"
    LAUNCH_APP = "launch_app"
    MEDIA_CONTROL = "media_control"
    SYSTEM_CHANGE = "system_change"
    DANGEROUS = "dangerous"


@dataclass
class ActionResult:
    """Structured outcome of an action execution."""

    success: bool
    message: str
    data: dict[str, Any] = field(default_factory=dict)
    error_code: str | None = None

    @property
    def status(self) -> str:
        return "success" if self.success else (self.error_code or "failed")


@dataclass
class ActionSpec:
    """Definition of a single validated desktop action."""

    action_id: str
    description: str
    permission: PermissionLevel
    requires_confirmation: bool
    handler: Callable[[dict[str, Any]], ActionResult]
    required_args: tuple[str, ...] = ()
    timeout_sec: float = 5.0


class ActionRegistry:
    """Central registry preventing arbitrary or unvalidated command execution."""

    def __init__(self) -> None:
        self._actions: dict[str, ActionSpec] = {}

    def register(self, spec: ActionSpec) -> None:
        """Register a validated ActionSpec."""
        self._actions[spec.action_id] = spec

    def get(self, action_id: str) -> ActionSpec | None:
        return self._actions.get(action_id)

    def list_actions(self) -> list[ActionSpec]:
        return list(self._actions.values())

    def execute(self, action_id: str, args: dict[str, Any] | None = None) -> ActionResult:
        """Validate arguments and execute a registered action safely."""
        spec = self._actions.get(action_id)
        if spec is None:
            return ActionResult(False, f"Unsupported action: {action_id}")
        if spec.permission == PermissionLevel.DANGEROUS:
            return ActionResult(False, f"Action '{action_id}' is blocked for safety.")

        payload = args or {}
        for req in spec.required_args:
            val = payload.get(req)
            if val is None or (isinstance(val, str) and not val.strip()):
                return ActionResult(False, f"Missing required argument '{req}' for {action_id}.")

        try:
            res = spec.handler(payload)
            logger.info("Executed tool=%s success=%s", action_id, res.success)
            return res
        except Exception as exc:  # noqa: BLE001
            logger.warning("Tool=%s raised error: %s", action_id, exc)
            return ActionResult(False, f"Action '{action_id}' failed: {exc}", error_code="exception")

    def to_tool_summary(self) -> str:
        """Return a compact, safe description of registered tools for LLM prompts."""
        lines = []
        for spec in self._actions.values():
            if spec.permission == PermissionLevel.DANGEROUS:
                continue
            args_txt = f" (required args: {', '.join(spec.required_args)})" if spec.required_args else ""
            lines.append(f"- {spec.action_id}: {spec.description}{args_txt}")
        return "\n".join(lines)
