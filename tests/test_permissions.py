"""Tests for permission checks and action-bound confirmations."""

from ruvi.actions.registry import ActionResult, ActionSpec, PermissionLevel
from ruvi.assistant.engine import AssistantEngine
from ruvi.assistant.permissions import create_pending_confirmation, needs_confirmation
from ruvi.settings import RuviSettings


def test_read_only_never_requires_confirmation():
    spec = ActionSpec("system.time", "Read time", PermissionLevel.READ_ONLY, False, lambda _: ActionResult(True, "ok"))
    settings = RuviSettings(confirm_app_launch=True, confirm_system_changes=True)
    assert needs_confirmation(spec, settings) is False


def test_system_change_respects_setting():
    spec = ActionSpec("media.mute", "Mute audio", PermissionLevel.MEDIA_CONTROL, True, lambda _: ActionResult(True, "ok"))
    assert needs_confirmation(spec, RuviSettings(confirm_system_changes=True)) is True
    assert needs_confirmation(spec, RuviSettings(confirm_system_changes=False)) is False


def test_confirmation_is_bound_to_specific_action():
    spec = ActionSpec("media.mute", "Mute audio", PermissionLevel.MEDIA_CONTROL, True, lambda _: ActionResult(True, "ok"))
    pending = create_pending_confirmation(spec, {"muted": True})
    assert pending.action_id == "media.mute"
    assert pending.args == {"muted": True}
    assert len(pending.confirmation_id) >= 8


def test_generic_yes_does_not_execute_unconfirmed_action():
    engine = AssistantEngine()
    reply = engine.process("yes", RuviSettings())
    assert "supported" in reply.text.lower()
    assert reply.pending_confirmation is None
