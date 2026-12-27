"""Tests for ActionRegistry, argument validation, and mocked application discovery."""

from pathlib import Path

from ruvi.actions.applications import DesktopApp, resolve_application
from ruvi.actions.registry import ActionRegistry, ActionResult, ActionSpec, PermissionLevel
from ruvi.actions.system_info import handle_get_date, handle_get_system_usage, handle_get_time


def test_registry_blocks_dangerous_and_missing_args():
    reg = ActionRegistry()
    reg.register(
        ActionSpec(
            "apps.launch",
            "Launch app",
            PermissionLevel.LAUNCH_APP,
            False,
            lambda args: ActionResult(True, f"launched {args['app_name']}"),
            required_args=("app_name",),
        )
    )
    reg.register(
        ActionSpec(
            "danger.wipe",
            "Wipe",
            PermissionLevel.DANGEROUS,
            True,
            lambda _: ActionResult(True, "should never run"),
        )
    )

    assert reg.execute("apps.launch", {}).success is False
    assert reg.execute("apps.launch", {"app_name": "   "}).success is False
    assert reg.execute("apps.launch", {"app_name": "firefox"}).success is True
    assert reg.execute("danger.wipe", {}).success is False
    assert reg.execute("nonexistent", {}).success is False


def test_read_only_system_handlers(monkeypatch):
    assert handle_get_time({}).success is True
    assert handle_get_date({}).success is True
    usage = handle_get_system_usage({})
    assert usage.success is True
    assert "CPU usage" in usage.message

    def _boom(*_, **__):
        raise OSError("proc unavailable")

    monkeypatch.setattr("ruvi.actions.system_info.psutil.cpu_percent", _boom)
    failed = handle_get_system_usage({})
    assert failed.success is False
    assert "unavailable" in failed.message.lower()


def test_application_resolution_aliases():
    catalog = [
        DesktopApp("Firefox Web Browser", ["firefox"], "firefox"),
        DesktopApp("COSMIC Files", ["cosmic-files"], "com.system76.cosmicfiles"),
        DesktopApp("COSMIC Text Editor", ["cosmic-edit"], "com.system76.cosmicedit"),
    ]
    assert resolve_application("browser", catalog).desktop_id == "firefox"
    assert resolve_application("file manager", catalog).desktop_id == "com.system76.cosmicfiles"
    assert resolve_application("code editor", catalog).desktop_id == "com.system76.cosmicedit"
    assert resolve_application("nonexistent-app-xyz", catalog) is None
