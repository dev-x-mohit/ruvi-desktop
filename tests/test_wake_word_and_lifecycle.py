"""Unit tests for WakeWordDetector and single-owner lifecycle transitions (mocked)."""

from pathlib import Path
from unittest.mock import MagicMock

from ruvi.application import RuviApplication
from ruvi.audio.wake_word import WakeWordDetector, validate_wake_word_model
from ruvi.services.event_bus import CompanionState
from ruvi.settings import RuviSettings


def test_wake_word_missing_model_and_bad_extension(tmp_path: Path):
    ok, msg = validate_wake_word_model(tmp_path / "missing.onnx")
    assert ok is False
    assert "not found" in msg.lower()

    bad = tmp_path / "model.txt"
    bad.write_text("not onnx", encoding="utf-8")
    ok2, msg2 = validate_wake_word_model(bad)
    assert ok2 is False
    assert ".onnx" in msg2


def test_wake_word_start_emits_error_when_model_missing(tmp_path: Path):
    det = WakeWordDetector()
    errors = []
    det.wake_error.connect(errors.append)
    started = det.start(model_path=tmp_path / "hey_ruvi.onnx")
    assert started is False
    assert len(errors) == 1
    assert "not found" in errors[0].lower()


def test_wake_word_score_frame_mocked_session():
    det = WakeWordDetector()
    fake_session = MagicMock()
    fake_session.run.return_value = [[[0.82]]]
    det._session = fake_session
    det._input_name = "input"

    pcm = b"\x00\x01" * WakeWordDetector.FRAME_SAMPLES
    score = det.score_frame(pcm)
    assert 0.8 <= score <= 0.85


def test_wake_word_settings_clamping():
    s = RuviSettings.from_dict(
        {"privacy": {"wake_word_threshold": 5.0, "wake_word_cooldown_sec": 0.01}}
    )
    assert s.wake_word_threshold == 0.99
    assert s.wake_word_cooldown_sec == 0.5


def test_stale_tts_finished_does_not_override_listening_mocked(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = RuviApplication([])
    app._set_state(CompanionState.LISTENING, "Listening…")
    # Stale playback_finished must not reset LISTENING to IDLE
    app._on_tts_finished()
    assert app._state == CompanionState.LISTENING

    # Stop during active processing transitions through CANCELLING cleanly
    app._processing = True
    app._on_stop_requested()
    assert app._state == CompanionState.CANCELLING
    assert app._processing is False
    app.shutdown()
