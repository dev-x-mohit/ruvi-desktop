"""Tests for RŪVI Intelligence Bridge: routing, modes, escalation, privacy, and UI (mocked)."""

import json
from unittest.mock import MagicMock

from ruvi.application import RuviApplication
from ruvi.assistant.conversation import ConversationManager
from ruvi.assistant.engine import AssistantEngine
from ruvi.assistant.providers import (
    AntigravityAdapter,
    LLMProvider,
    ModelInfo,
    ProviderError,
    ProviderResult,
    ResearchProvider,
)
from ruvi.assistant.router import IntelligenceRouter
from ruvi.settings import RuviSettings


class _MockProvider(LLMProvider):
    def __init__(self, pid: str, reply: str | Exception, available: bool = True) -> None:
        self.provider_id = pid
        self._reply = reply
        self._available = available
        self.calls: list[list[dict[str, str]]] = []

    def health_check(self) -> ModelInfo:
        return ModelInfo(self.provider_id, "mock-model", self._available, "mock")

    def get_model_info(self) -> ModelInfo:
        return self.health_check()

    def cancel(self) -> None:
        pass

    def generate_response(self, messages, timeout_sec: float = 30.0) -> str:
        self.calls.append(messages)
        if isinstance(self._reply, Exception):
            raise self._reply
        return self._reply


class _MockResearch(ResearchProvider):
    def __init__(self, enabled: bool = True) -> None:
        super().__init__(enabled=enabled)
        self.called = False

    def execute(self, messages, timeout_sec: float = 10.0) -> ProviderResult:
        self.called = True
        return ProviderResult(
            text="Python 3.14 added template strings.",
            provider_id="research",
            success=True,
            research_performed=True,
            sources=["https://docs.python.org/3.14/whatsnew/"],
        )


def test_solar_system_local_mode_never_calls_remote_mocked():
    local = _MockProvider("ollama", json.dumps({"intent": "chat", "reply_text": "The solar system has 8 planets."}))
    adv = _MockProvider("advanced", json.dumps({"intent": "chat", "reply_text": "remote"}))
    router = IntelligenceRouter(local_provider=local, advanced_provider=adv)
    eng = AssistantEngine(router=router)
    s = RuviSettings(intelligence_mode="local", ollama_enabled=True, remote_enabled=True)

    r = eng.process("Explain the solar system.", s, ConversationManager())
    assert r.success is True
    assert r.provider_id == "ollama"
    assert len(local.calls) == 1
    assert len(adv.calls) == 0


def test_auto_mode_uses_local_without_unnecessary_escalation_mocked():
    local = _MockProvider("ollama", json.dumps({"intent": "chat", "reply_text": "Gravity pulls mass together."}))
    adv = _MockProvider("advanced", json.dumps({"intent": "chat", "reply_text": "remote"}))
    router = IntelligenceRouter(local_provider=local, advanced_provider=adv)
    eng = AssistantEngine(router=router)
    s = RuviSettings(intelligence_mode="auto", ollama_enabled=True, remote_enabled=True)

    r = eng.process("What is gravity?", s, ConversationManager())
    assert r.provider_id == "ollama"
    assert len(adv.calls) == 0


def test_auto_mode_escalates_on_local_failure_with_consent_mocked():
    local = _MockProvider("ollama", ProviderError("timeout", "Local timed out"))
    adv = _MockProvider("advanced", json.dumps({"intent": "chat", "reply_text": "Escalated answer."}))
    router = IntelligenceRouter(local_provider=local, advanced_provider=adv)
    eng = AssistantEngine(router=router)
    s = RuviSettings(intelligence_mode="auto", ollama_enabled=True, remote_enabled=True, confirm_remote_escalation=True)
    conv = ConversationManager()
    for i in range(6):
        conv.add_turn("user", f"turn {i}")

    r1 = eng.process("Analyze a large technical design", s, conv)
    assert r1.pending_confirmation is not None
    assert r1.pending_confirmation.action_id == "provider.remote_escalate"
    assert r1.pending_confirmation.args["context_limit"] == 4
    assert len(adv.calls) == 0

    res = eng.execute_confirmed(r1.pending_confirmation, s, conv)
    assert res.success is True
    assert "Escalated answer." in res.message
    # Verify bounded context (system + <=4 history turns + current user prompt)
    assert len(adv.calls[0]) <= 6


def test_advanced_mode_and_unconfigured_error_mocked():
    adv = _MockProvider("advanced", json.dumps({"intent": "chat", "reply_text": "Advanced response."}))
    router = IntelligenceRouter(advanced_provider=adv)
    eng = AssistantEngine(router=router)
    s = RuviSettings(intelligence_mode="advanced", remote_enabled=True, confirm_remote_escalation=False)
    r = eng.process("Explain the solar system.", s, ConversationManager())
    assert r.success is True
    assert r.provider_id == "advanced"

    # Unconfigured advanced mode produces clear error
    eng_unconf = AssistantEngine(router=IntelligenceRouter())
    s_bad = RuviSettings(intelligence_mode="advanced", remote_enabled=False)
    r_bad = eng_unconf.process("Explain the solar system.", s_bad, ConversationManager())
    assert r_bad.success is False
    assert "not configured" in r_bad.text.lower() or "no healthy" in r_bad.text.lower()


def test_research_used_only_when_enabled_and_sources_returned_mocked():
    res_prov = _MockResearch(enabled=True)
    local = _MockProvider("ollama", json.dumps({"intent": "chat", "reply_text": "Local guess."}))
    router = IntelligenceRouter(local_provider=local, research_provider=res_prov)
    eng = AssistantEngine(router=router)
    s = RuviSettings(intelligence_mode="auto", research_enabled=True, confirm_remote_escalation=False)

    r = eng.process("What changed in the latest Python release?", s, ConversationManager())
    assert res_prov.called is True
    assert r.provider_id == "research"
    assert r.sources and "docs.python.org" in r.sources[0]

    # When research is disabled, no research claims are made
    res_off = _MockResearch(enabled=False)
    router2 = IntelligenceRouter(local_provider=local, research_provider=res_off)
    eng2 = AssistantEngine(router=router2)
    s2 = RuviSettings(intelligence_mode="auto", research_enabled=False)
    r2 = eng2.process("What changed in the latest Python release?", s2, ConversationManager())
    assert res_off.called is False
    assert not r2.sources


def test_antigravity_unavailable_produces_honest_handoff():
    ag = AntigravityAdapter()
    assert ag.health_check().available is False

    eng = AssistantEngine()
    s = RuviSettings(intelligence_mode="auto")
    r = eng.process("Diagnose a multi-file software bug across the codebase", s, ConversationManager())
    assert r.provider_id == "antigravity"
    assert "unavailable" in r.text.lower()
    assert "has not modified any files" in r.text.lower()


def test_ui_reflects_mode_selection_mocked(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setattr("ruvi.settings.user_config_dir", lambda: tmp_path / "config")
    app = RuviApplication([])
    app.window._cycle_mode()
    assert app.window._mode_btn.text() in ("LOCAL", "AUTO", "ADVANCED")
    app.shutdown()
