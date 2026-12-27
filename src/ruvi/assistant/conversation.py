"""Session conversation state wrapping ShortTermMemory and optional history."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ruvi.assistant.memory import MemoryTurn, ShortTermMemory
from ruvi.assistant.permissions import PendingConfirmation
from ruvi.settings import user_data_dir


class ConversationManager:
    """Manages bounded short-term memory and pending action confirmations."""

    def __init__(self, max_turns: int = 12) -> None:
        self.memory = ShortTermMemory(max_turns=max_turns)
        self.pending: PendingConfirmation | None = None
        self._history_file: Path = user_data_dir() / "history.json"

    @property
    def turns(self) -> list[MemoryTurn]:
        return self.memory.turns

    def add_turn(
        self,
        role: str,
        text: str,
        persist: bool = False,
        tool_name: str | None = None,
        tool_args: dict[str, Any] | None = None,
        tool_success: bool | None = None,
    ) -> None:
        self.memory.add(
            role=role,
            text=text,
            tool_name=tool_name,
            tool_args=tool_args,
            tool_success=tool_success,
        )
        if persist:
            self._save_history()

    def clear(self) -> None:
        self.memory.clear()
        self.pending = None
        if self._history_file.is_file():
            try:
                self._history_file.unlink()
            except OSError:
                pass

    def _save_history(self) -> None:
        try:
            self._history_file.parent.mkdir(parents=True, exist_ok=True)
            payload = [
                {"role": t.role, "text": t.text, "timestamp": t.timestamp}
                for t in self.memory.turns
            ]
            self._history_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except OSError:
            pass
