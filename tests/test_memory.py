"""Unit tests for short-term context buffer and SQLite persistent memory."""

from pathlib import Path
import pytest

from ruvi.assistant.memory import PersistentMemoryStore, ShortTermMemory


def test_short_term_memory_bounds_and_secret_redaction():
    mem = ShortTermMemory(max_turns=4)
    for i in range(6):
        mem.add("user", f"msg {i}")
    assert len(mem.turns) == 4
    assert mem.turns[0].text == "msg 2"

    mem.add("user", "my key is sk-1234567890abcdef1234")
    assert mem.turns[-1].text == "[redacted secret]"
    mem.clear()
    assert len(mem.turns) == 0


def test_persistent_memory_crud_and_secret_rejection(tmp_path: Path):
    store = PersistentMemoryStore(db_path=tmp_path / "memory.db")
    m1 = store.remember("I prefer concise answers", category="preference")
    m2 = store.remember("Working on RUVI Linux assistant", category="project")
    assert len(store.list_memories()) == 2
    assert len(store.search("RUVI")) == 1

    with pytest.raises(ValueError):
        store.remember("password=mysecretpassword")

    assert store.forget_by_id(m1.id) is True
    assert len(store.list_memories()) == 1
    assert store.forget_matching("RUVI") == 1
    assert len(store.list_memories()) == 0

    store.remember("temp item")
    assert store.clear_all() == 1
    assert len(store.list_memories()) == 0
