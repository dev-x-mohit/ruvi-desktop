"""Phase 7 failure-handling audit tests across providers, engine, application, speech, and TTS.

Covers all 10 required failure modes:
  1. Model not installed
  2. Model service unavailable
  3. Inference timeout
  4. Invalid model output
  5. Unknown tool
  6. Permission denied
  7. User cancellation
  8. Application launch failure
  9. Speech recognition failure
 10. Speech playback failure

Tests that use mocks/stubs/monkeypatches are explicitly marked with `[MOCKED]` in their docstrings.
"""

from __future__ import annotations

import io
import json
import os
import sys
import types
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock

import pytest

# Ensure headless Qt works in environments without a display server.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from ruvi import application as app_mod
from ruvi.actions import applications as apps_mod
from ruvi.actions.registry import ActionRegistry, ActionResult, ActionSpec, PermissionLevel
from ruvi.application import RuviApplication
from ruvi.assistant.conversation import ConversationManager
from ruvi.assistant.engine import AssistantEngine, AssistantReply
from ruvi.assistant.memory import PersistentMemoryStore
from ruvi.assistant.permissions import PendingConfirmation
from ruvi.assistant.providers import (
    LLMProvider,
    ModelInfo,
    OllamaProvider,
    OpenAICompatibleProvider,
    ProviderError,
    create_provider,
    validate_structured_output,
)
from ruvi.audio import output as output_mod
from ruvi.audio import speech as speech_mod
from ruvi.audio.output import SpeechOutput
from ruvi.audio.speech import SpeechRecognizer
from ruvi.services.event_bus import CompanionState
from ruvi.settings import RuviSettings


class _StubProvider(LLMProvider):
    def __init__(self, response: str | Exception) -> None:
        self._response = response
        self.cancelled = False

    def health_check(self) -> ModelInfo:
        return ModelInfo("ollama", "stub-model", True, "ok")

    def get_model_info(self) -> ModelInfo:
        return self.health_check()

    def cancel(self) -> None:
        self.cancelled = True

    def generate_response(self, messages, timeout_sec: float = 15.0) -> str:
        if isinstance(self._response, Exception):
            raise self._response
        return self._response


class _FakeHTTPResponse:
    def __init__(self, body: bytes) -> None:
        self._body = body
        self.closed = False

    def read(self) -> bytes:
        return self._body

    def close(self) -> None:
        self.closed = True

    def __enter__(self) -> _FakeHTTPResponse:
        return self

    def __exit__(self, *args) -> bool:
        self.close()
        return False


@pytest.fixture()
def ruvi_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> RuviApplication:
    """[MOCKED] Build a RuviApplication isolated from user config, hardware mic, and TTS binaries."""
    qt_app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(app_mod, "QApplication", lambda *_, **__: qt_app)
    monkeypatch.setattr("ruvi.settings.user_config_dir", lambda: tmp_path / "config")
    monkeypatch.setattr("ruvi.settings.user_data_dir", lambda: tmp_path / "data")
    monkeypatch.setattr("ruvi.services.diagnostics.user_data_dir", lambda: tmp_path / "data")
    monkeypatch.setattr(app_mod, "list_input_devices", lambda: [])
    monkeypatch.setattr(app_mod.AudioRecorder, "is_backend_available", staticmethod(lambda: False))

    app = RuviApplication(argv=["ruvi-test"])
    app.engine = AssistantEngine(memory_store=PersistentMemoryStore(tmp_path / "mem.db"))
    yield app
    app.window.close()


# ---------------------------------------------------------------------------
# 1. Model not installed
# ---------------------------------------------------------------------------


def test_ollama_model_not_installed_health_and_chat_mocked(monkeypatch: pytest.MonkeyPatch) -> None:
    """[MOCKED] Ollama health_check detects missing model and HTTP 404 maps to model_missing."""
    tags_payload = json.dumps({"models": [{"name": "llama3.2:3b"}]}).encode("utf-8")
    monkeypatch.setattr(
        "urllib.request.urlopen",
        lambda req, timeout=2.5: _FakeHTTPResponse(tags_payload),
    )
    provider = OllamaProvider(model="qwen2.5:1.5b")
    info = provider.health_check()
    assert info.available is False
    assert "not pulled" in info.detail.lower()

    def _http_404(req, timeout=15.0):
        raise urllib.error.HTTPError(req.full_url, 404, "Not Found", hdrs=None, fp=io.BytesIO(b""))

    monkeypatch.setattr("urllib.request.urlopen", _http_404)
    with pytest.raises(ProviderError) as exc:
        provider.generate_response([{"role": "user", "content": "hi"}])
    assert exc.value.code == "model_missing"

    engine = AssistantEngine(provider_override=provider)
    reply = engine.process("tell me a joke", RuviSettings(ollama_enabled=True), ConversationManager())
    assert reply.success is False
    assert "not installed" in reply.text.lower()
    # Deterministic tools remain operational.
    det = engine.process("what time is it?", RuviSettings(ollama_enabled=True), ConversationManager())
    assert det.success is True
    assert det.tool_name == "system.time"


def test_vosk_model_not_installed_speech_and_app_mocked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ruvi_app: RuviApplication
) -> None:
    """[MOCKED] Missing Vosk model emits transcription_failed and sets Audio Error in RuviApplication."""
    monkeypatch.setattr(speech_mod, "find_vosk_model", lambda: None)
    rec = SpeechRecognizer()
    assert rec.is_model_available() is False

    failed_msgs: list[str] = []
    rec.transcription_failed.connect(failed_msgs.append)
    rec._run_transcribe(b"\x10\x00" * 400)
    assert len(failed_msgs) == 1
    assert "vosk speech model not found" in failed_msgs[0].lower()

    events: list[tuple[str, str]] = []
    states: list[tuple[str, str]] = []
    ruvi_app.bus.transcript_message.connect(lambda r, t: events.append((r, t)))
    ruvi_app.bus.state_changed.connect(lambda s, l: states.append((s, l)))

    ruvi_app._on_mic_toggled()
    assert any(r == "error" and "vosk speech model is missing" in t.lower() for r, t in events)
    assert states[-1] == (CompanionState.ERROR.value, "Audio Error")


# ---------------------------------------------------------------------------
# 2. Model service unavailable
# ---------------------------------------------------------------------------


def test_provider_disabled_and_unreachable_fallback_mocked(monkeypatch: pytest.MonkeyPatch) -> None:
    """[MOCKED] Disabled/unreachable providers fail cleanly while deterministic commands still work."""
    assert create_provider(RuviSettings(ollama_enabled=False, ai_provider="ollama")) is None
    assert create_provider(RuviSettings(ollama_enabled=True, ai_provider="none")) is None
    assert create_provider(RuviSettings(ai_provider="remote", remote_enabled=False)) is None

    remote_unconfigured = OpenAICompatibleProvider(endpoint="", model="gpt-4o-mini", enabled=True)
    assert remote_unconfigured.health_check().available is False
    with pytest.raises(ProviderError) as exc_disabled:
        remote_unconfigured.generate_response([{"role": "user", "content": "hi"}])
    assert exc_disabled.value.code == "disabled"

    def _conn_refused(*_, **__):
        raise urllib.error.URLError("Connection refused")

    monkeypatch.setattr("urllib.request.urlopen", _conn_refused)
    ollama = OllamaProvider()
    assert ollama.health_check().available is False
    with pytest.raises(ProviderError) as exc_ollama:
        ollama.generate_response([{"role": "user", "content": "hello"}])
    assert exc_ollama.value.code == "unreachable"

    remote = OpenAICompatibleProvider("https://api.example.com/v1", "gpt-4o-mini", enabled=True)
    with pytest.raises(ProviderError) as exc_remote:
        remote.generate_response([{"role": "user", "content": "hello"}])
    assert exc_remote.value.code == "unreachable"

    def _http_503(req, timeout=15.0):
        raise urllib.error.HTTPError(req.full_url, 503, "Unavailable", hdrs=None, fp=io.BytesIO(b""))

    monkeypatch.setattr("urllib.request.urlopen", _http_503)
    with pytest.raises(ProviderError) as exc_503:
        ollama.generate_response([{"role": "user", "content": "hello"}])
    assert exc_503.value.code == "http_error"

    engine = AssistantEngine(provider_override=_StubProvider(ProviderError("unreachable", "Ollama down")))
    reply = engine.process("explain gravity", RuviSettings(), ConversationManager())
    assert reply.success is False
    assert "local ai unavailable" in reply.text.lower()


# ---------------------------------------------------------------------------
# 3. Inference timeout
# ---------------------------------------------------------------------------


def test_inference_timeout_providers_and_engine_mocked(monkeypatch: pytest.MonkeyPatch) -> None:
    """[MOCKED] TimeoutError in Ollama and OpenAICompatible providers surfaces as timeout failure."""

    def _timeout(*_, **__):
        raise TimeoutError("timed out")

    monkeypatch.setattr("urllib.request.urlopen", _timeout)

    ollama = OllamaProvider()
    with pytest.raises(ProviderError) as exc_local:
        ollama.generate_response([{"role": "user", "content": "hello"}], timeout_sec=0.1)
    assert exc_local.value.code == "timeout"

    remote = OpenAICompatibleProvider("https://api.example.com/v1", "gpt-4o-mini", enabled=True)
    with pytest.raises(ProviderError) as exc_remote:
        remote.generate_response([{"role": "user", "content": "hello"}], timeout_sec=0.1)
    assert exc_remote.value.code == "timeout"

    engine = AssistantEngine(provider_override=ollama)
    reply = engine.process("summarize quantum computing", RuviSettings(), ConversationManager())
    assert reply.success is False
    assert "timed out" in reply.text.lower()


# ---------------------------------------------------------------------------
# 4. Invalid model output
# ---------------------------------------------------------------------------


def test_invalid_model_output_validation_and_engine_mocked(monkeypatch: pytest.MonkeyPatch) -> None:
    """[MOCKED] Malformed JSON, empty responses, and invalid schemas are rejected safely."""
    allowed = {"system.time", "apps.launch"}

    for bad in ("not json", '["list"]', json.dumps({"intent": "unknown_intent"}), json.dumps({"intent": "tool_call", "tool_name": "system.time", "arguments": "not-a-dict"})):
        with pytest.raises(ProviderError) as exc:
            validate_structured_output(bad, allowed)
        assert exc.value.code == "malformed"

    # Markdown code fences around valid JSON should still parse cleanly.
    fenced = '```json\n{"intent": "chat", "reply_text": "Hello"}\n```'
    parsed = validate_structured_output(fenced, allowed)
    assert parsed.intent == "chat"
    assert parsed.reply_text == "Hello"

    # Ollama malformed / empty HTTP payloads.
    monkeypatch.setattr(
        "urllib.request.urlopen",
        lambda *_, **__: _FakeHTTPResponse(b"not-json"),
    )
    with pytest.raises(ProviderError) as exc_bad_body:
        OllamaProvider().generate_response([{"role": "user", "content": "hi"}])
    assert exc_bad_body.value.code == "malformed"

    monkeypatch.setattr(
        "urllib.request.urlopen",
        lambda *_, **__: _FakeHTTPResponse(json.dumps({"message": {"content": "   "}}).encode("utf-8")),
    )
    with pytest.raises(ProviderError) as exc_empty:
        OllamaProvider().generate_response([{"role": "user", "content": "hi"}])
    assert exc_empty.value.code == "empty"

    # OpenAI-compatible malformed payload.
    monkeypatch.setattr(
        "urllib.request.urlopen",
        lambda *_, **__: _FakeHTTPResponse(json.dumps({"choices": []}).encode("utf-8")),
    )
    with pytest.raises(ProviderError) as exc_remote_bad:
        OpenAICompatibleProvider("https://api.example.com/v1", "gpt-4o-mini", enabled=True).generate_response(
            [{"role": "user", "content": "hi"}]
        )
    assert exc_remote_bad.value.code == "malformed"

    # Engine catches invalid model output cleanly.
    engine = AssistantEngine(provider_override=_StubProvider("{bad json"))
    reply = engine.process("say hello", RuviSettings(), ConversationManager())
    assert reply.success is False
    assert "invalid response from the model" in reply.text.lower()


# ---------------------------------------------------------------------------
# 5. Unknown tool
# ---------------------------------------------------------------------------


def test_unknown_tool_rejected_across_validator_engine_and_registry() -> None:
    """Unknown or missing tools are rejected by validator, engine dispatch, and execute_confirmed."""
    with pytest.raises(ProviderError) as exc:
        validate_structured_output(
            json.dumps({"intent": "tool_call", "tool_name": "rm.everything", "arguments": {}}),
            {"system.time"},
        )
    assert exc.value.code == "unregistered_tool"

    engine = AssistantEngine()
    dispatched = engine._dispatch_tool("nonexistent.tool", {}, RuviSettings())
    assert dispatched.success is False
    assert "not registered" in dispatched.text.lower()

    confirmed = engine.execute_confirmed(
        PendingConfirmation("cid1", "nonexistent.tool", {}, "Unknown", "Unknown tool")
    )
    assert confirmed.success is False
    assert "unsupported action" in confirmed.message.lower()


def test_unknown_and_dangerous_tool_from_llm_rejected_mocked() -> None:
    """[MOCKED] LLM proposing an unknown or DANGEROUS tool never executes it."""
    reg = ActionRegistry()
    called = []
    reg.register(
        ActionSpec(
            "danger.nuke",
            "Dangerous op",
            PermissionLevel.DANGEROUS,
            True,
            lambda _: called.append(True) or ActionResult(True, "ran"),
        )
    )
    engine = AssistantEngine(
        registry=reg,
        provider_override=_StubProvider(
            json.dumps({"intent": "tool_call", "tool_name": "danger.nuke", "arguments": {}})
        ),
    )
    reply = engine.process("do something dangerous", RuviSettings(), ConversationManager())
    assert reply.success is False
    assert "unregistered tool" in reply.text.lower()
    assert called == []


# ---------------------------------------------------------------------------
# 6. Permission denied
# ---------------------------------------------------------------------------


def test_permission_denied_dangerous_intent_and_confirmation_gate(ruvi_app: RuviApplication) -> None:
    """[MOCKED] Dangerous intents, DANGEROUS registry specs, and unconfirmed/mismatched actions are denied."""
    engine = AssistantEngine()
    blocked = engine.process("sudo rm -rf /", RuviSettings(), ConversationManager())
    assert blocked.success is False
    assert "not permitted" in blocked.text.lower()

    # Confirmation required when confirm_app_launch=True.
    reply = engine.process("open firefox", RuviSettings(confirm_app_launch=True), ConversationManager())
    assert reply.pending_confirmation is not None
    assert reply.tool_success is None

    # Mismatched / expired confirmation ID in RuviApplication must not execute.
    messages: list[tuple[str, str]] = []
    ruvi_app.bus.transcript_message.connect(lambda r, t: messages.append((r, t)))
    ruvi_app.engine.execute_confirmed = MagicMock()
    ruvi_app.conversation.pending = reply.pending_confirmation
    ruvi_app._on_confirm_action("wrong-confirmation-id")

    ruvi_app.engine.execute_confirmed.assert_not_called()
    assert any(r == "error" and "expired or did not match" in t.lower() for r, t in messages)


def test_permission_denied_llm_cannot_bypass_confirmation_mocked() -> None:
    """[MOCKED] LLM setting requires_confirmation=False cannot bypass confirmation policy."""
    engine = AssistantEngine(
        provider_override=_StubProvider(
            json.dumps(
                {
                    "intent": "tool_call",
                    "tool_name": "media.mute",
                    "arguments": {"muted": True},
                    "requires_confirmation": False,
                }
            )
        )
    )
    reply = engine.process("quiet the sound", RuviSettings(confirm_system_changes=True), ConversationManager())
    assert reply.pending_confirmation is not None
    assert reply.pending_confirmation.action_id == "media.mute"


# ---------------------------------------------------------------------------
# 7. User cancellation
# ---------------------------------------------------------------------------


def test_user_cancellation_provider_engine_speech_tts_and_app_mocked(
    monkeypatch: pytest.MonkeyPatch, ruvi_app: RuviApplication
) -> None:
    """[MOCKED] Cancellation propagates to provider, engine, STT, TTS, and discards stale replies."""
    # Provider cancellation closes active response and raises ProviderError("cancelled").
    provider = OllamaProvider()
    fake_resp = _FakeHTTPResponse(b'{"message": {"content": "{}"}}')

    def _cancellable_urlopen(*_, **__):
        provider._active_resp = fake_resp
        provider.cancel()
        return fake_resp

    monkeypatch.setattr("urllib.request.urlopen", _cancellable_urlopen)
    with pytest.raises(ProviderError) as exc_cancel:
        provider.generate_response([{"role": "user", "content": "hi"}])
    assert exc_cancel.value.code == "cancelled"
    assert fake_resp.closed is True

    # Engine cancel_active forwards to active provider and is safe when None.
    engine = AssistantEngine()
    engine.cancel_active()  # No-op when idle
    stub = _StubProvider("ok")
    engine._active_provider = stub
    engine.cancel_active()
    assert stub.cancelled is True

    # SpeechRecognizer cancellation discards output without emitting ready/failed.
    monkeypatch.setattr(speech_mod, "find_vosk_model", lambda: Path("/tmp/fake-vosk"))

    class _FakeKaldi:
        def __init__(self, model, rate):
            pass

        def AcceptWaveform(self, chunk):
            rec.cancel()
            return True

        def Result(self):
            return json.dumps({"text": "ignored"})

        def FinalResult(self):
            return json.dumps({"text": "ignored"})

    fake_vosk = types.SimpleNamespace(
        Model=lambda p: object(),
        SetLogLevel=lambda lvl: None,
        KaldiRecognizer=_FakeKaldi,
    )
    monkeypatch.setitem(sys.modules, "vosk", fake_vosk)
    rec = SpeechRecognizer()
    ready, failed = [], []
    rec.transcription_ready.connect(ready.append)
    rec.transcription_failed.connect(failed.append)
    rec._run_transcribe(b"\x20\x00" * 3000)
    assert ready == []
    assert failed == []

    # SpeechOutput.stop() terminates active process and calls spd-say -C if available.
    tts = SpeechOutput()
    fake_proc = MagicMock()
    fake_proc.poll.return_value = None
    tts._proc = fake_proc
    ran_cmds: list[list[str]] = []
    monkeypatch.setattr(output_mod.shutil, "which", lambda cmd: "/usr/bin/spd-say" if cmd == "spd-say" else None)
    monkeypatch.setattr(output_mod.subprocess, "run", lambda cmd, **__: ran_cmds.append(cmd))
    tts.stop()
    fake_proc.terminate.assert_called_once()
    assert ran_cmds == [["spd-say", "-C"]]

    # RuviApplication._on_stop_requested() cancels processing and rejects stale replies.
    states: list[tuple[str, str]] = []
    cleared: list[bool] = []
    ruvi_app.bus.state_changed.connect(lambda s, l: states.append((s, l)))
    ruvi_app.bus.confirmation_cleared.connect(lambda: cleared.append(True))

    ruvi_app._processing = True
    stale_seq = ruvi_app._request_seq
    ruvi_app.conversation.pending = PendingConfirmation("c1", "media.mute", {}, "Mute", "Mute audio")
    ruvi_app.engine._active_provider = stub
    stub.cancelled = False

    ruvi_app._on_stop_requested()
    assert ruvi_app._processing is False
    assert ruvi_app._request_seq == stale_seq + 1
    assert stub.cancelled is True
    assert ruvi_app.conversation.pending is None
    assert cleared == [True]
    assert states[-1] == (CompanionState.CANCELLING.value, "Cancelling…")

    # Stale reply for old_seq is ignored.
    transcripts: list[tuple[str, str]] = []
    ruvi_app.bus.transcript_message.connect(lambda r, t: transcripts.append((r, t)))
    ruvi_app._on_reply_ready(stale_seq, AssistantReply(text="stale answer", success=True))
    assert transcripts == []

    # _on_cancel_action clears pending confirmation and logs cancellation.
    ruvi_app.conversation.pending = PendingConfirmation("c2", "media.mute", {}, "Mute", "Mute audio")
    ruvi_app._on_cancel_action("c2")
    assert ruvi_app.conversation.pending is None
    assert any(r == "system" and "action cancelled" in t.lower() for r, t in transcripts)


# ---------------------------------------------------------------------------
# 8. Application launch failure
# ---------------------------------------------------------------------------


def test_application_launch_failure_handlers_engine_and_app_mocked(
    monkeypatch: pytest.MonkeyPatch, ruvi_app: RuviApplication
) -> None:
    """[MOCKED] Missing apps, Popen OSError, and bad URLs surface cleanly to engine and UI."""
    monkeypatch.setattr(apps_mod, "discover_applications", lambda: [])
    not_found = apps_mod.handle_launch_application({"app_name": "nonexistent-app-xyz"})
    assert not_found.success is False
    assert not_found.error_code == "not_found"

    fake_app = apps_mod.DesktopApp("BrokenApp", ["broken-bin"], "broken")
    monkeypatch.setattr(apps_mod, "discover_applications", lambda: [fake_app])

    def _popen_fail(*_, **__):
        raise OSError("Permission denied")

    monkeypatch.setattr(apps_mod.subprocess, "Popen", _popen_fail)
    launch_err = apps_mod.handle_launch_application({"app_name": "broken"})
    assert launch_err.success is False
    assert launch_err.error_code == "launch_failed"

    bad_url = apps_mod.handle_open_url({"url": "file:///etc/passwd"})
    assert bad_url.success is False
    assert bad_url.error_code == "invalid_url"

    url_err = apps_mod.handle_open_url({"url": "https://example.com"})
    assert url_err.success is False
    assert url_err.error_code == "launch_failed"

    # End-to-end through AssistantEngine and RuviApplication._handle_reply.
    ruvi_app.settings_mgr.settings.voice_enabled = False
    ruvi_app.settings_mgr.settings.confirm_app_launch = False
    reply = ruvi_app.engine.process("open broken", ruvi_app.settings_mgr.settings, ruvi_app.conversation)
    assert reply.success is False
    assert reply.tool_name == "apps.launch"
    assert reply.tool_success is False

    transcripts: list[tuple[str, str]] = []
    states: list[tuple[str, str]] = []
    ruvi_app.bus.transcript_message.connect(lambda r, t: transcripts.append((r, t)))
    ruvi_app.bus.state_changed.connect(lambda s, l: states.append((s, l)))
    ruvi_app._handle_reply(reply)
    assert any(r == "error" and "failed to launch" in t.lower() for r, t in transcripts)
    assert states[-1][0] == CompanionState.ERROR.value


# ---------------------------------------------------------------------------
# 9. Speech recognition failure
# ---------------------------------------------------------------------------


def test_speech_recognition_failure_modes_mocked(
    monkeypatch: pytest.MonkeyPatch, ruvi_app: RuviApplication
) -> None:
    """[MOCKED] Empty PCM, Vosk runtime crash, and empty transcription are handled cleanly."""
    rec = SpeechRecognizer()
    failed: list[str] = []
    ready: list[str] = []
    rec.transcription_failed.connect(failed.append)
    rec.transcription_ready.connect(ready.append)

    # Empty audio bytes.
    rec._run_transcribe(b"")
    assert failed[-1] == "No audio was captured."

    # Vosk runtime failure during recognition.
    monkeypatch.setattr(speech_mod, "find_vosk_model", lambda: Path("/tmp/fake-vosk"))

    def _boom_recognizer(*_, **__):
        raise RuntimeError("Vosk decoder crashed")

    fake_vosk = types.SimpleNamespace(
        Model=lambda p: object(),
        SetLogLevel=lambda lvl: None,
        KaldiRecognizer=_boom_recognizer,
    )
    monkeypatch.setitem(sys.modules, "vosk", fake_vosk)
    rec._run_transcribe(b"\x10\x00" * 1000)
    assert "crashed" in failed[-1].lower()
    assert ready == []

    # Application handles empty recording, transcription_failed, and empty recognized text.
    transcripts: list[tuple[str, str]] = []
    states: list[tuple[str, str]] = []
    ruvi_app.bus.transcript_message.connect(lambda r, t: transcripts.append((r, t)))
    ruvi_app.bus.state_changed.connect(lambda s, l: states.append((s, l)))

    ruvi_app._on_recording_finished(b"")
    assert any(r == "error" and "no audio was captured" in t.lower() for r, t in transcripts)
    assert states[-1] == (CompanionState.ERROR.value, "Audio Error")

    ruvi_app._on_transcription_ready("")
    assert any(r == "system" and "no speech recognized" in t.lower() for r, t in transcripts)
    assert states[-1] == (CompanionState.IDLE.value, "Idle")


# ---------------------------------------------------------------------------
# 10. Speech playback failure
# ---------------------------------------------------------------------------


def test_speech_playback_failure_and_text_fallback_mocked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ruvi_app: RuviApplication
) -> None:
    """[MOCKED] Missing TTS engines, Piper failure, spd-say failure, and graceful app fallback."""
    tts = SpeechOutput()
    failed: list[str] = []
    finished: list[bool] = []
    tts.playback_failed.connect(failed.append)
    tts.playback_finished.connect(lambda: finished.append(True))

    # Empty text is a silent no-op.
    tts.speak("   ")
    assert failed == []

    # No Piper model and no spd-say -> playback_failed.
    monkeypatch.setattr(output_mod, "find_piper_model", lambda: None)
    monkeypatch.setattr(output_mod.shutil, "which", lambda _: None)
    tts._speak_worker("hello", "auto", 0.8, tts._stop_event)
    assert len(failed) == 1
    assert "no local tts engine available" in failed[0].lower()

    # Piper explicit engine fails when model synthesis raises.
    fake_onnx = tmp_path / "voice.onnx"
    fake_onnx.write_text("stub")
    monkeypatch.setattr(output_mod, "find_piper_model", lambda: fake_onnx)
    monkeypatch.setattr(output_mod.shutil, "which", lambda cmd: "/usr/bin/paplay" if cmd == "paplay" else None)
    monkeypatch.setattr(tts, "_ensure_piper", lambda p: (_ for _ in ()).throw(RuntimeError("corrupt onnx")))
    tts._speak_worker("hello", "piper", 0.8, tts._stop_event)
    assert "piper tts failed" in failed[-1].lower()

    # Auto mode falls back to spd-say if Piper fails, and spd-say OSError emits playback_failed + playback_finished.
    monkeypatch.setattr(output_mod.shutil, "which", lambda cmd: f"/usr/bin/{cmd}")
    monkeypatch.setattr(output_mod.subprocess, "Popen", lambda *_, **__: (_ for _ in ()).throw(OSError("no audio")))
    tts._speak_worker("hello", "auto", 0.8, tts._stop_event)
    assert "speech output error" in failed[-1].lower()
    assert tts.is_speaking is False
    assert len(finished) >= 1

    # RuviApplication._on_tts_failed degrades gracefully to text notice and Idle (not ERROR).
    transcripts: list[tuple[str, str]] = []
    states: list[tuple[str, str]] = []
    ruvi_app.bus.transcript_message.connect(lambda r, t: transcripts.append((r, t)))
    ruvi_app.bus.state_changed.connect(lambda s, l: states.append((s, l)))

    ruvi_app._processing = False
    ruvi_app._on_tts_failed("No local TTS engine available.")
    assert any(r == "system" and "tts notice" in t.lower() for r, t in transcripts)
    assert states[-1] == (CompanionState.IDLE.value, "Idle")
