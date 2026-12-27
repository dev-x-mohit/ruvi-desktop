"""Offline speech-to-text using Vosk in a background worker."""

from __future__ import annotations

import json
import logging
import threading
from pathlib import Path

import numpy as np
import shiboken6
from PySide6.QtCore import QObject, Signal

from ruvi.services.diagnostics import find_vosk_model

logger = logging.getLogger("ruvi.audio.speech")


def _normalize_quiet_pcm16(pcm_bytes: bytes) -> bytes:
    """Remove DC offset and boost quiet 16-bit PCM without letting click pops block gain."""
    count = len(pcm_bytes) // 2
    if count == 0:
        return pcm_bytes
    samples = np.frombuffer(pcm_bytes[: count * 2], dtype=np.int16).astype(np.float32)
    # Remove microphone DC bias before computing energy or feeding Vosk.
    samples -= float(np.mean(samples))

    # Use 99.5th percentile instead of raw max so a single mouse-click pop doesn't disable gain.
    ref_peak = float(np.percentile(np.abs(samples), 99.5))
    rms = float(np.sqrt(np.mean(samples * samples)))
    if ref_peak < 150.0 and rms < 40.0:
        return np.clip(np.rint(samples), -32768, 32767).astype(np.int16).tobytes()

    if ref_peak < 8000.0:
        gain = min(8.0, 14000.0 / max(ref_peak, 1.0))
        samples *= gain

    return np.clip(np.rint(samples), -32768, 32767).astype(np.int16).tobytes()


class SpeechRecognizer(QObject):
    """Lazy-loading offline Vosk speech recognizer."""

    transcription_ready = Signal(str)
    transcription_failed = Signal(str)

    SAMPLE_RATE = 16000

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._model = None
        self._model_path: Path | None = None
        self._lock = threading.Lock()
        self._cancelled = False

    def is_model_available(self) -> bool:
        return find_vosk_model() is not None

    def cancel(self) -> None:
        """Mark any in-flight transcription result as discarded."""
        self._cancelled = True

    def transcribe_async(self, pcm_bytes: bytes) -> None:
        """Transcribe 16 kHz mono s16le PCM bytes on a background thread."""
        self._cancelled = False
        thread = threading.Thread(
            target=self._run_transcribe,
            args=(pcm_bytes,),
            daemon=True,
            name="ruvi-stt-worker",
        )
        thread.start()

    def _ensure_model(self):
        with self._lock:
            model_path = find_vosk_model()
            if model_path is None:
                raise FileNotFoundError(
                    "Vosk speech model not found in ~/.local/share/ruvi/models/vosk/. "
                    "Run scripts/download-models.sh to install vosk-model-small-en-us-0.15."
                )
            if self._model is None or self._model_path != model_path:
                from vosk import Model, SetLogLevel  # noqa: PLC0415

                SetLogLevel(-1)
                self._model = Model(str(model_path))
                self._model_path = model_path
            return self._model

    def _run_transcribe(self, pcm_bytes: bytes) -> None:
        if not pcm_bytes:
            if shiboken6.isValid(self):
                self.transcription_failed.emit("No audio was captured.")
            return
        try:
            from vosk import KaldiRecognizer  # noqa: PLC0415

            model = self._ensure_model()
            if self._cancelled:
                return
            prepared = _normalize_quiet_pcm16(pcm_bytes)
            # Pad 200 ms of trailing silence so Vosk cleanly flushes the final word.
            prepared_with_pad = prepared + (b"\x00\x00" * int(self.SAMPLE_RATE * 0.2))
            rec = KaldiRecognizer(model, self.SAMPLE_RATE)
            parts: list[str] = []
            step = 4000
            for idx in range(0, len(prepared_with_pad), step):
                if self._cancelled:
                    return
                if rec.AcceptWaveform(prepared_with_pad[idx : idx + step]):
                    seg = str(json.loads(rec.Result()).get("text", "")).strip()
                    if seg:
                        parts.append(seg)
            if self._cancelled:
                return
            tail = str(json.loads(rec.FinalResult()).get("text", "")).strip()
            if tail:
                parts.append(tail)
            text = " ".join(parts).strip()
            logger.info("Vosk transcribed %d bytes into %d chars", len(pcm_bytes), len(text))
            if not self._cancelled and shiboken6.isValid(self):
                self.transcription_ready.emit(text)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Vosk transcription failed: %s", exc)
            if not self._cancelled and shiboken6.isValid(self):
                self.transcription_failed.emit(str(exc))
