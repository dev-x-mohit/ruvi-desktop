"""Tests for speech preprocessing and Vosk model selection."""

from __future__ import annotations

import numpy as np

from ruvi.audio.speech import _normalize_quiet_pcm16
from ruvi.services import diagnostics


def test_normalize_removes_dc_offset_and_boosts_quiet_speech_despite_click() -> None:
    rng = np.random.default_rng(0)
    # Quiet speech-like signal (~600 amplitude) with a large DC bias (+2000) and a single click pop.
    samples = (rng.normal(0, 250, 4000) + 2000).astype(np.int16)
    samples[10] = 25000  # click transient
    out = np.frombuffer(_normalize_quiet_pcm16(samples.tobytes()), dtype=np.int16)

    # DC offset should be near zero and quiet speech should be boosted.
    assert abs(float(np.mean(out))) < 50.0
    assert float(np.percentile(np.abs(out), 95)) > 1500.0


def test_find_vosk_model_prefers_regional_and_larger_models(tmp_path, monkeypatch) -> None:
    vosk_dir = tmp_path / "models" / "vosk"
    small_us = vosk_dir / "vosk-model-small-en-us-0.15"
    en_in = vosk_dir / "vosk-model-en-in-0.5"
    for d in (small_us, en_in):
        (d / "am").mkdir(parents=True)
        (d / "am" / "final.mdl").write_text("stub")

    monkeypatch.setattr(diagnostics, "user_data_dir", lambda: tmp_path)
    assert diagnostics.find_vosk_model() == en_in
