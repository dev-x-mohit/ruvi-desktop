"""Bounded short-term memory and opt-in SQLite persistent memory."""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ruvi.settings import user_data_dir

_SECRET_PATTERN = re.compile(
    r"(sk-[a-zA-Z0-9]{16,}|ghp_[a-zA-Z0-9]{20,}|password\s*[:=]|api[_-]?key\s*[:=]|bearer\s+[a-zA-Z0-9._-]+)",
    re.I,
)


def contains_secret(text: str) -> bool:
    """Detect obvious credentials/tokens so they are never persisted."""
    return bool(_SECRET_PATTERN.search(text))


@dataclass
class MemoryTurn:
    """Single turn in short-term conversational memory."""

    role: str  # "user" | "assistant" | "tool" | "system"
    text: str
    tool_name: str | None = None
    tool_args: dict[str, Any] = field(default_factory=dict)
    tool_success: bool | None = None
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class ShortTermMemory:
    """Bounded in-memory conversation buffer for contextual resolution."""

    def __init__(self, max_turns: int = 12) -> None:
        self.max_turns = max(2, min(30, max_turns))
        self.turns: list[MemoryTurn] = []

    def set_max_turns(self, max_turns: int) -> None:
        self.max_turns = max(2, min(30, max_turns))
        if len(self.turns) > self.max_turns:
            self.turns = self.turns[-self.max_turns :]

    def add(
        self,
        role: str,
        text: str,
        tool_name: str | None = None,
        tool_args: dict[str, Any] | None = None,
        tool_success: bool | None = None,
    ) -> None:
        clean = "[redacted secret]" if contains_secret(text) else text
        self.turns.append(
            MemoryTurn(
                role=role,
                text=clean,
                tool_name=tool_name,
                tool_args=dict(tool_args or {}),
                tool_success=tool_success,
            )
        )
        if len(self.turns) > self.max_turns:
            self.turns = self.turns[-self.max_turns :]

    def last_user_query(self, skip_latest: bool = False) -> str | None:
        users = [t.text for t in self.turns if t.role == "user"]
        if skip_latest and len(users) >= 2:
            return users[-2]
        if not skip_latest and users:
            return users[-1]
        return None

    def last_assistant_reply(self) -> str | None:
        for t in reversed(self.turns):
            if t.role == "assistant":
                return t.text
        return None

    def last_tool_call(self) -> MemoryTurn | None:
        for t in reversed(self.turns):
            if t.tool_name is not None:
                return t
        return None

    def to_llm_messages(self, limit: int = 8) -> list[dict[str, str]]:
        msgs: list[dict[str, str]] = []
        for t in self.turns[-limit:]:
            if t.role in ("user", "assistant"):
                msgs.append({"role": t.role, "content": t.text})
            elif t.role == "tool" and t.tool_name:
                msgs.append(
                    {
                        "role": "system",
                        "content": f"[Tool {t.tool_name} result (success={t.tool_success})]: {t.text}",
                    }
                )
        return msgs

    def summarize(self) -> str:
        if not self.turns:
            return "Our conversation is empty right now."
        lines = []
        for t in self.turns[-6:]:
            if t.role in ("user", "assistant"):
                prefix = "You" if t.role == "user" else "RŪVI"
                lines.append(f"{prefix}: {t.text[:100]}")
        return "Recent conversation:\n" + "\n".join(lines)

    def clear(self) -> None:
        self.turns.clear()


@dataclass
class SavedMemory:
    """User-approved persistent memory entry."""

    id: int
    category: str
    content: str
    created_at: str


class PersistentMemoryStore:
    """Explicitly enabled local SQLite store for user-approved memories."""

    VALID_CATEGORIES = ("preference", "project", "fact", "task")

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or (user_data_dir() / "memory.db")
        self._initialized = False

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=3.0)
        if not self._initialized:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.commit()
            self._initialized = True
        return conn

    def remember(self, content: str, category: str = "fact") -> SavedMemory:
        clean = content.strip()
        if not clean:
            raise ValueError("Memory content cannot be empty.")
        if contains_secret(clean):
            raise ValueError("Refusing to store secrets, passwords, or API tokens in memory.")
        cat = category if category in self.VALID_CATEGORIES else "fact"
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO memories (category, content, created_at) VALUES (?, ?, ?)",
                (cat, clean, now),
            )
            conn.commit()
            return SavedMemory(id=int(cur.lastrowid), category=cat, content=clean, created_at=now)

    def list_memories(self, category: str | None = None) -> list[SavedMemory]:
        if not self.db_path.exists():
            return []
        with self._connect() as conn:
            if category and category in self.VALID_CATEGORIES:
                rows = conn.execute(
                    "SELECT id, category, content, created_at FROM memories WHERE category = ? ORDER BY id DESC",
                    (category,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id, category, content, created_at FROM memories ORDER BY id DESC"
                ).fetchall()
        return [SavedMemory(id=r[0], category=r[1], content=r[2], created_at=r[3]) for r in rows]

    def search(self, query: str) -> list[SavedMemory]:
        if not self.db_path.exists():
            return []
        like = f"%{query.strip()}%"
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, category, content, created_at FROM memories WHERE content LIKE ? ORDER BY id DESC LIMIT 10",
                (like,),
            ).fetchall()
        return [SavedMemory(id=r[0], category=r[1], content=r[2], created_at=r[3]) for r in rows]

    def forget_by_id(self, mem_id: int) -> bool:
        if not self.db_path.exists():
            return False
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM memories WHERE id = ?", (mem_id,))
            conn.commit()
            return cur.rowcount > 0

    def forget_matching(self, query: str) -> int:
        if not self.db_path.exists():
            return 0
        like = f"%{query.strip()}%"
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM memories WHERE content LIKE ?", (like,))
            conn.commit()
            return cur.rowcount

    def clear_all(self) -> int:
        if not self.db_path.exists():
            return 0
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM memories")
            conn.commit()
            return cur.rowcount
