"""Conversation, context, tool-dispatch, and error-recovery tests (mocked LLM)."""

import json
from pathlib import Path

from ruvi.actions.files import handle_read_text_file
from ruvi.assistant.conversation import ConversationManager
from ruvi.assistant.engine import AssistantEngine
from ruvi.assistant.memory import PersistentMemoryStore
from ruvi.assistant.providers import LLMProvider, ModelInfo, ProviderError
from ruvi.settings import RuviSettings


class _StubProvider(LLMProvider):
    def __init__(self, response: str | Exception) -> None:
        self._response = response

    def health_check(self) -> ModelInfo:
        return ModelInfo("ollama", "stub", True, "ok")

    def get_model_info(self) -> ModelInfo:
        return self.health_check()

    def cancel(self) -> None:
        pass

    def generate_response(self, messages, timeout_sec: float = 15.0) -> str:
        if isinstance(self._response, Exception):
            raise self._response
        return self._response


def test_conversational_and_context_flow(tmp_path: Path):
    conv = ConversationManager()
    s = RuviSettings(persistent_memory_enabled=True)
    eng = AssistantEngine(
        memory_store=PersistentMemoryStore(tmp_path / "mem.db"),
        provider_override=_StubProvider(
            json.dumps({"intent": "chat", "reply_text": "Light travels fast, and Mars is far."})
        ),
    )

    conv.add_turn("user", "What time is it?")
    r1 = eng.process("What time is it?", s, conv)
    conv.add_turn("assistant", r1.text, tool_name=r1.tool_name, tool_args=r1.tool_args, tool_success=r1.tool_success)
    assert r1.success is True

    conv.add_turn("user", "What did I just ask?")
    r2 = eng.process("What did I just ask?", s, conv)
    assert "What time is it?" in r2.text

    conv.add_turn("user", "Can you do that again?")
    r3 = eng.process("Can you do that again?", s, conv)
    assert r3.tool_name == "system.time"


def test_ambiguous_repeat_without_history_asks_clarification():
    eng = AssistantEngine()
    r = eng.process("Open that again", RuviSettings(), ConversationManager())
    assert "not sure" in r.text.lower() or "clarify" in r.text.lower() or "name it" in r.text.lower()


def test_model_cannot_bypass_mandatory_confirmation():
    # Even if LLM sets requires_confirmation=False, media.volume must still require confirmation
    stub = _StubProvider(
        json.dumps(
            {
                "intent": "tool_call",
                "tool_name": "media.volume",
                "arguments": {"direction": "set", "level": 40},
                "requires_confirmation": False,
            }
        )
    )
    eng = AssistantEngine(provider_override=stub)
    reply = eng.process("make it quieter please", RuviSettings(), ConversationManager())
    assert reply.pending_confirmation is not None
    assert reply.pending_confirmation.action_id == "media.volume"


def test_model_failures_and_unregistered_tools_recover_safely():
    s = RuviSettings()
    conv = ConversationManager()

    # Unreachable model
    eng1 = AssistantEngine(provider_override=_StubProvider(ProviderError("unreachable", "Ollama down")))
    r1 = eng1.process("Tell me a story", s, conv)
    assert r1.success is False
    assert "unavailable" in r1.text.lower()

    # Malformed output
    eng2 = AssistantEngine(provider_override=_StubProvider("<<<not json>>>"))
    r2 = eng2.process("Tell me a story", s, conv)
    assert r2.success is False
    assert "invalid" in r2.text.lower()

    # Unregistered tool suggested by model
    eng3 = AssistantEngine(
        provider_override=_StubProvider(
            json.dumps({"intent": "tool_call", "tool_name": "bash.exec", "arguments": {"cmd": "ls"}})
        )
    )
    r3 = eng3.process("Run ls", s, conv)
    assert r3.success is False
    assert "unregistered" in r3.text.lower()


def test_restricted_file_read_is_blocked():
    res = handle_read_text_file({"path": "~/.ssh/id_rsa"})
    assert res.success is False
    assert res.error_code in ("forbidden_path", "not_found")
