"""Unit tests for LLM providers and strict structured output validation (mocked network)."""

import json
import urllib.error
import pytest

from ruvi.assistant.providers import (
    OllamaProvider,
    OpenAICompatibleProvider,
    ProviderError,
    create_provider,
    validate_structured_output,
)
from ruvi.settings import RuviSettings


def test_remote_provider_disabled_by_default():
    s = RuviSettings(ai_provider="remote", remote_enabled=False, remote_endpoint="https://api.example.com/v1")
    assert create_provider(s) is None

    remote = OpenAICompatibleProvider("https://api.example.com/v1", "gpt-4o-mini", enabled=False)
    assert remote.health_check().available is False
    with pytest.raises(ProviderError) as exc:
        remote.generate_response([{"role": "user", "content": "hi"}])
    assert exc.value.code == "disabled"


def test_ollama_unreachable_returns_clean_error(monkeypatch):
    def _fail(*_, **__):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr("urllib.request.urlopen", _fail)
    p = OllamaProvider(base_url="http://127.0.0.1:11434", model="qwen2.5:1.5b")
    info = p.health_check()
    assert info.available is False
    with pytest.raises(ProviderError) as exc:
        p.generate_response([{"role": "user", "content": "hello"}])
    assert exc.value.code == "unreachable"


def test_validate_structured_output_rejects_malformed_and_unregistered_tools():
    allowed = {"system.time", "apps.launch"}

    with pytest.raises(ProviderError) as e1:
        validate_structured_output("not json at all", allowed)
    assert e1.value.code == "malformed"

    with pytest.raises(ProviderError) as e2:
        validate_structured_output(json.dumps({"intent": "tool_call", "tool_name": "shell.exec", "arguments": {}}), allowed)
    assert e2.value.code == "unregistered_tool"

    with pytest.raises(ProviderError) as e3:
        validate_structured_output(json.dumps({"intent": "tool_call", "tool_name": "system.time", "arguments": "bad"}), allowed)
    assert e3.value.code == "malformed"

    ok = validate_structured_output(
        json.dumps({"intent": "tool_call", "tool_name": "system.time", "arguments": {}, "confidence": 0.9}),
        allowed,
    )
    assert ok.intent == "tool_call"
    assert ok.tool_name == "system.time"
