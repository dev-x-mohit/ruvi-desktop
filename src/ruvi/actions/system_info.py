"""Read-only system information actions (time, date, battery, CPU/RAM)."""

from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

import psutil

from ruvi.actions.registry import ActionResult


def handle_get_time(_: dict[str, Any]) -> ActionResult:
    now = datetime.now()
    return ActionResult(True, f"It is {now.strftime('%I:%M %p').lstrip('0')}.")


def handle_get_date(_: dict[str, Any]) -> ActionResult:
    now = datetime.now()
    return ActionResult(True, f"Today is {now.strftime('%A, %B %d, %Y')}.")


def handle_get_battery(_: dict[str, Any]) -> ActionResult:
    power_dir = Path("/sys/class/power_supply")
    if not power_dir.is_dir():
        return ActionResult(False, "Power supply information is not available on this system.")

    batteries = sorted(p for p in power_dir.iterdir() if p.name.startswith("BAT"))
    if not batteries:
        return ActionResult(False, "No battery detected on this machine.")

    bat = batteries[0]
    try:
        cap = (bat / "capacity").read_text(encoding="utf-8").strip()
        status = (bat / "status").read_text(encoding="utf-8").strip().lower()
        return ActionResult(
            True,
            f"Battery is at {cap}% ({status}).",
            data={"capacity": int(cap), "status": status},
        )
    except OSError as exc:
        return ActionResult(False, f"Could not read battery status: {exc}")


def handle_get_system_usage(_: dict[str, Any]) -> ActionResult:
    try:
        cpu = psutil.cpu_percent(interval=0.2)
        mem = psutil.virtual_memory()
    except (OSError, RuntimeError) as exc:
        return ActionResult(False, f"System usage metrics are unavailable: {exc}")
    used_gb = mem.used / (1024**3)
    total_gb = mem.total / (1024**3)
    return ActionResult(
        True,
        f"CPU usage is {cpu:.0f}%. Memory usage is {mem.percent:.0f}% ({used_gb:.1f} of {total_gb:.1f} GB).",
        data={"cpu_percent": cpu, "mem_percent": mem.percent},
    )


def handle_get_disk_space(_: dict[str, Any]) -> ActionResult:
    try:
        usage = shutil.disk_usage(Path.home())
    except OSError as exc:
        return ActionResult(False, f"Disk usage unavailable: {exc}", error_code="io_error")
    free_gb = usage.free / (1024**3)
    total_gb = usage.total / (1024**3)
    pct = (usage.used / usage.total) * 100.0 if usage.total else 0.0
    return ActionResult(
        True,
        f"Home disk usage is {pct:.0f}% ({free_gb:.1f} GB free of {total_gb:.1f} GB).",
        data={"free_gb": round(free_gb, 1), "total_gb": round(total_gb, 1)},
    )


def handle_get_network_status(_: dict[str, Any]) -> ActionResult:
    try:
        stats = psutil.net_if_stats()
    except (OSError, RuntimeError) as exc:
        return ActionResult(False, f"Network status unavailable: {exc}", error_code="io_error")
    active = [name for name, st in stats.items() if st.isup and name != "lo"]
    if active:
        return ActionResult(True, f"Network interface active: {', '.join(active)}.")
    return ActionResult(True, "No active external network interface detected (offline).")
