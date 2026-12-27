"""Deterministic natural-language intent parser and safety filter for RŪVI."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any


@dataclass
class IntentMatch:
    """Structured parse result from user text."""

    intent: str
    action_id: str | None = None
    args: dict[str, Any] = field(default_factory=dict)
    is_blocked: bool = False
    reason: str = ""


_DANGEROUS_PATTERNS = (
    re.compile(r"\b(rm\s+-rf|erase\s+disk|format\s+|mkfs|dd\s+if=)\b", re.I),
    re.compile(r"\b(delete|remove|erase)\b.*\b(files?|folders?|directories|directory|disk)\b", re.I),
    re.compile(r"\b(sudo|su\s+-|chmod\s+777|chown\s+root)\b", re.I),
    re.compile(r"\b(shutdown|reboot|poweroff|halt)\b", re.I),
    re.compile(r"\b(apt\s+install|apt\s+remove|pip\s+install|curl\s+.*\|\s*bash|eval\s*\()\b", re.I),
    re.compile(r"[;&|`$]"),
)


def parse_intent(text: str) -> IntentMatch:
    """Parse user text into a deterministic intent or mark unsafe requests as blocked."""
    clean = text.strip()
    lower = clean.lower()

    if not clean:
        return IntentMatch(intent="empty")

    for pat in _DANGEROUS_PATTERNS:
        if pat.search(clean):
            return IntentMatch(
                intent="blocked",
                is_blocked=True,
                reason="That action is not permitted in RŪVI for safety.",
            )

    # Immediate cancellation / UI control
    if re.search(r"\b(cancel that|never mind|don't do that|changed my mind)\b", lower) or lower in ("cancel", "stop", "abort"):
        return IntentMatch(intent="cancel")
    if re.search(r"\b(stop speaking|be quiet|silence|shut up|stop talking)\b", lower):
        return IntentMatch(intent="stop_speech")
    if re.search(r"\b(mute\s+(?:r[uū]vi|yourself)|disable voice|voice off)\b", lower):
        return IntentMatch(intent="mute_ruvi")
    if re.search(r"\b(unmute\s+(?:r[uū]vi|yourself)|enable voice|voice on)\b", lower):
        return IntentMatch(intent="unmute_ruvi")
    if re.search(r"\b(open settings|settings|preferences)\b", lower):
        return IntentMatch(intent="open_settings")
    if re.search(r"\b(minimize|hide window|hide ruvi)\b", lower):
        return IntentMatch(intent="minimize_window")
    if re.search(r"\b(clear chat|clear conversation|clear history)\b", lower):
        return IntentMatch(intent="clear_conversation")
    if lower in ("help", "help me", "what can you do", "commands", "what can you do?", "what tools can you use", "which tools can you use"):
        return IntentMatch(intent="help")

    # Contextual / memory meta-intents
    if re.search(r"\b(what did i just ask|what was my last question)\b", lower):
        return IntentMatch(intent="context_last_question")
    if re.search(r"\b(repeat that|say that again|repeat your last)\b", lower):
        return IntentMatch(intent="context_repeat")
    if re.search(r"\b(summarize (?:our |the )?conversation|recap)\b", lower):
        return IntentMatch(intent="context_summarize")
    if re.search(r"\b(forget recent context|clear recent context|reset context)\b", lower):
        return IntentMatch(intent="context_forget")
    if re.search(r"\b(open that again|do that again|run that again|repeat that action)\b", lower):
        return IntentMatch(intent="context_repeat_action")
    if re.search(r"\b(why did you choose that|explain that)\b", lower):
        return IntentMatch(intent="context_explain")

    # Persistent memory intents
    rem_match = re.match(r"^(?:please\s+)?remember\s+(?:that\s+)?(.+)$", lower)
    if rem_match:
        return IntentMatch(intent="memory_remember", args={"content": clean[rem_match.start(1):].strip()})
    if re.search(r"\b(clear my saved memories|delete all memories|wipe memories)\b", lower):
        return IntentMatch(intent="memory_clear_all")
    if re.search(r"\b(show my saved memories|what do you remember|list memories)\b", lower):
        return IntentMatch(intent="memory_list")
    forget_match = re.match(r"^(?:please\s+)?forget\s+(?:that\s+)?(.+)$", lower)
    if forget_match:
        return IntentMatch(intent="memory_forget", args={"query": forget_match.group(1).strip()})

    # Read-only system info
    if re.search(r"\b(what time|current time|time is it|tell me the time|how late is it)\b", lower):
        return IntentMatch(intent="action", action_id="system.time")
    if re.search(r"\b(what date|today'?s date|what day is it|current date)\b", lower):
        return IntentMatch(intent="action", action_id="system.date")
    if re.search(r"\b(battery|power status|charge level)\b", lower):
        return IntentMatch(intent="action", action_id="system.battery")
    if re.search(r"\b(cpu|c\s*p\s*u|processor usage|memory|ram|system usage|resource usage)\b", lower):
        return IntentMatch(intent="action", action_id="system.usage")
    if re.search(r"\b(disk space|storage|free space|disk usage)\b", lower):
        return IntentMatch(intent="action", action_id="system.disk")
    if re.search(r"\b(network status|am i online|internet connection|wifi status)\b", lower):
        return IntentMatch(intent="action", action_id="system.network")
    if re.search(r"\b(list apps|list applications|installed apps|what apps)\b", lower):
        return IntentMatch(intent="action", action_id="apps.list")

    # Running app check
    running_match = re.match(r"^is\s+(.+?)\s+running\??$", lower)
    if running_match:
        return IntentMatch(intent="action", action_id="apps.is_running", args={"app_name": running_match.group(1).strip()})

    # Directory listing
    list_dir_match = re.match(r"^(?:list|show)\s+(?:files\s+in\s+|my\s+)?(documents|downloads|desktop|pictures|music|videos|home)(?:\s+folder|\s+directory)?$", lower)
    if list_dir_match:
        folder = list_dir_match.group(1).capitalize()
        path_arg = "~" if folder == "Home" else f"~/{folder}"
        return IntentMatch(intent="action", action_id="files.list", args={"path": path_arg})

    # System audio & media
    if re.search(r"\b(unmute audio|unmute volume|unmute system|unmute sound|unmute the audio)\b", lower):
        return IntentMatch(intent="action", action_id="media.mute", args={"muted": False})
    if re.search(r"\b(mute audio|mute volume|mute system|mute sound|mute the audio)\b", lower):
        return IntentMatch(intent="action", action_id="media.mute", args={"muted": True})

    vol_set = re.search(r"\bset\s+(?:the\s+)?volume\s+(?:to\s+)?(\d{1,3})\s*%?", lower)
    if vol_set:
        level = max(0, min(100, int(vol_set.group(1))))
        return IntentMatch(
            intent="action",
            action_id="media.volume",
            args={"direction": "set", "level": level},
        )
    if re.search(r"\b(volume up|increase volume|louder|turn (?:the )?volume up)\b", lower):
        return IntentMatch(intent="action", action_id="media.volume", args={"direction": "up"})
    if re.search(r"\b(volume down|decrease volume|quieter|make it quieter|turn (?:the )?volume down)\b", lower):
        return IntentMatch(intent="action", action_id="media.volume", args={"direction": "down"})
    if re.fullmatch(r"(?:please\s+)?(?:play|pause|play/pause|resume|pause music|play music|toggle playback)", lower):
        return IntentMatch(intent="action", action_id="media.play_pause")

    # Open / Launch application (including natural phrasings)
    browser_match = re.search(r"\bget\s+(?:my\s+)?(browser|web browser)\s+running\b", lower)
    if browser_match:
        return IntentMatch(intent="action", action_id="apps.launch", args={"app_name": "browser"})

    open_match = re.match(r"^(?:please\s+)?(?:can you\s+)?(?:open|launch|start)\s+(?:my\s+|the\s+)?(.+?)[.!?]?$", lower)
    if open_match:
        target = open_match.group(1).strip()
        if target:
            return IntentMatch(
                intent="action",
                action_id="apps.launch",
                args={"app_name": target},
            )

    return IntentMatch(intent="chat")
