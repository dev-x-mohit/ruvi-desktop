"""Safe desktop-entry application discovery and launching (no shell=True)."""

from __future__ import annotations

import configparser
import shlex
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ruvi.actions.registry import ActionResult

_FIELD_CODES = {"%f", "%F", "%u", "%U", "%d", "%D", "%n", "%N", "%i", "%c", "%k", "%v", "%m"}

_ALIASES: dict[str, tuple[str, ...]] = {
    "browser": ("firefox", "brave", "chromium", "google-chrome"),
    "web browser": ("firefox", "brave", "chromium"),
    "code editor": ("cosmic-edit", "code", "vscode", "zed", "nvim"),
    "editor": ("cosmic-edit", "code", "gedit"),
    "file manager": ("cosmic-files", "nautilus", "thunar", "dolphin"),
    "files": ("cosmic-files", "nautilus"),
    "terminal": ("cosmic-term", "gnome-terminal", "alacritty", "kitty"),
}


@dataclass
class DesktopApp:
    """Validated desktop application entry."""

    name: str
    argv: list[str]
    desktop_id: str


def _parse_desktop_file(path: Path) -> DesktopApp | None:
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read(path, encoding="utf-8")
    except (OSError, configparser.Error):
        return None

    if "Desktop Entry" not in parser:
        return None
    entry = parser["Desktop Entry"]
    if entry.get("Type", "") != "Application":
        return None
    if entry.get("NoDisplay", "false").lower() == "true":
        return None
    if entry.get("Hidden", "false").lower() == "true":
        return None

    name = entry.get("Name", "").strip()
    exec_raw = entry.get("Exec", "").strip()
    if not name or not exec_raw:
        return None

    try:
        tokens = shlex.split(exec_raw)
    except ValueError:
        return None

    argv = [tok for tok in tokens if tok not in _FIELD_CODES]
    if not argv:
        return None

    exe = argv[0]
    if not (Path(exe).is_file() or shutil.which(exe) is not None):
        return None

    return DesktopApp(name=name, argv=argv, desktop_id=path.stem.lower())


def discover_applications() -> list[DesktopApp]:
    """Discover launchable applications from standard XDG desktop directories."""
    dirs = [
        Path.home() / ".local" / "share" / "applications",
        Path("/usr/share/applications"),
        Path("/var/lib/flatpak/exports/share/applications"),
    ]
    seen: dict[str, DesktopApp] = {}
    for d in dirs:
        if not d.is_dir():
            continue
        for desktop_file in sorted(d.glob("*.desktop")):
            app = _parse_desktop_file(desktop_file)
            if app is not None and app.name.lower() not in seen:
                seen[app.name.lower()] = app
    return sorted(seen.values(), key=lambda a: a.name.lower())


def resolve_application(query: str, apps: list[DesktopApp] | None = None) -> DesktopApp | None:
    """Resolve a user query or friendly alias to a validated DesktopApp."""
    clean = query.strip().lower()
    if not clean:
        return None

    catalog = apps if apps is not None else discover_applications()
    candidates = _ALIASES.get(clean, (clean,))

    for cand in candidates:
        # Exact match by name or desktop_id
        for app in catalog:
            if app.name.lower() == cand or app.desktop_id == cand:
                return app
        # Prefix / substring match across name, desktop_id, and executable
        for app in catalog:
            exe_name = Path(app.argv[0]).name.lower() if app.argv else ""
            if cand in app.name.lower() or cand in app.desktop_id or cand == exe_name:
                return app
    return None


def handle_list_applications(_: dict[str, Any]) -> ActionResult:
    apps = discover_applications()
    if not apps:
        return ActionResult(False, "No desktop applications were discovered.")
    sample = ", ".join(a.name for a in apps[:12])
    return ActionResult(
        True,
        f"Found {len(apps)} applications. Examples: {sample}.",
        data={"count": len(apps), "names": [a.name for a in apps]},
    )


def handle_launch_application(args: dict[str, Any]) -> ActionResult:
    query = str(args.get("app_name", "")).strip()
    app = resolve_application(query)
    if app is None:
        return ActionResult(False, f"I could not find an installed application matching '{query}'.", error_code="not_found")
    try:
        subprocess.Popen(
            app.argv,
            start_new_session=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return ActionResult(True, f"Opening {app.name}.", data={"app": app.name, "argv": app.argv})
    except OSError as exc:
        return ActionResult(False, f"Failed to launch {app.name}: {exc}", error_code="launch_failed")


def handle_check_app_running(args: dict[str, Any]) -> ActionResult:
    query = str(args.get("app_name", "")).strip()
    app = resolve_application(query)
    proc_name = Path(app.argv[0]).name if app and app.argv else query.lower()
    if not proc_name:
        return ActionResult(False, "Please specify an application name.", error_code="missing_arg")
    try:
        res = subprocess.run(
            ["pgrep", "-f", proc_name],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        running = res.returncode == 0
        label = app.name if app else query
        return ActionResult(
            True,
            f"{label} is currently running." if running else f"{label} does not appear to be running.",
            data={"running": running, "app": label},
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return ActionResult(False, f"Could not check running status: {exc}", error_code="check_failed")


def handle_open_url(args: dict[str, Any]) -> ActionResult:
    url = str(args.get("url", "")).strip()
    if not (url.startswith("https://") or url.startswith("http://")):
        return ActionResult(False, "Only http:// and https:// URLs can be opened.", error_code="invalid_url")
    try:
        subprocess.Popen(
            ["xdg-open", url],
            start_new_session=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return ActionResult(True, f"Opening {url} in your browser.", data={"url": url})
    except OSError as exc:
        return ActionResult(False, f"Could not open URL: {exc}", error_code="launch_failed")
