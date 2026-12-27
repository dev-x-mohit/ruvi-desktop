"""Offline 'Hey RŪVI' wake-word detector using local ONNX Runtime."""

from __future__ import annotations

import logging
import os
import shutil
import struct
import subprocess
import threading
import time
from pathlib import Path

import numpy as np
import shiboken6
from PySide6.QtCore import QObject, Signal

from ruvi.settings import user_data_dir

logger = logging.getLogger("ruvi.audio.wake_word")


def default_wake_word_model_path() -> Path:
    """Return the default local path for the custom Hey RŪVI ONNX model."""
    return user_data_dir() / "models" / "wakeword" / "hey_ruvi.onnx"


def validate_wake_word_model(model_path: Path) -> tuple[bool, str]:
    """Validate that a local ONNX wake-word model exists and loads."""
    if not model_path.is_file():
        return (
            False,
            f"Wake-word model not found at {model_path}. "
            "Train or place 'hey_ruvi.onnx' there before enabling wake-word mode.",
        )
    if model_path.suffix.lower() != ".onnx":
        return False, f"Invalid wake-word model format '{model_path.suffix}'; expected '.onnx'."
    try:
        import onnxruntime as ort  # noqa: PLC0415

        ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
        return True, f"Wake-word ONNX model ready ({model_path.name})."
    except Exception as exc:  # noqa: BLE001
        return False, f"Could not load wake-word model: {exc}"


class WakeWordDetector(QObject):
    """Opt-in offline wake-word detector with debouncing and cooldown."""

    wake_detected = Signal(float)
    wake_error = Signal(str)

    SAMPLE_RATE = 16000
    FRAME_SAMPLES = 1280  # 80 ms at 16 kHz
    FRAME_BYTES = FRAME_SAMPLES * 2
    REQUIRED_CONSECUTIVE = 2

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._lock = threading.Lock()
        self._proc: subprocess.Popen[bytes] | None = None
        self._stop_event = threading.Event()
        self._paused = False
        self._running = False
        self._session = None
        self._input_name = ""

    @property
    def is_running(self) -> bool:
        return self._running

    def set_paused(self, paused: bool) -> None:
        """Pause detection while RŪVI is actively listening, thinking, or speaking."""
        self._paused = paused

    def start(
        self,
        model_path: Path | None = None,
        device: str = "default",
        threshold: float = 0.55,
        cooldown_sec: float = 2.5,
    ) -> bool:
        """Start local wake-word monitoring if a valid ONNX model is present."""
        with self._lock:
            if self._running:
                return True
            target = model_path or default_wake_word_model_path()
            ok, msg = validate_wake_word_model(target)
            if not ok:
                if shiboken6.isValid(self):
                    self.wake_error.emit(msg)
                return False
            if shutil.which("parecord") is None:
                if shiboken6.isValid(self):
                    self.wake_error.emit("Audio capture backend 'parecord' is unavailable.")
                return False

            import onnxruntime as ort  # noqa: PLC0415

            self._session = ort.InferenceSession(str(target), providers=["CPUExecutionProvider"])
            self._input_name = self._session.get_inputs()[0].name

            cmd = [
                "parecord",
                f"--rate={self.SAMPLE_RATE}",
                "--channels=1",
                "--format=s16le",
                "--raw",
                "--latency-msec=80",
            ]
            if device and device != "default":
                cmd.append(f"--device={device}")

            try:
                self._proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            except OSError as exc:
                self._session = None
                if shiboken6.isValid(self):
                    self.wake_error.emit(f"Could not open microphone for wake-word: {exc}")
                return False

            self._stop_event.clear()
            self._running = True
            thread = threading.Thread(
                target=self._loop,
                args=(max(0.1, min(0.99, threshold)), max(0.5, cooldown_sec)),
                daemon=True,
                name="ruvi-wakeword-worker",
            )
            thread.start()
            return True

    def stop(self) -> None:
        """Stop wake-word monitoring and release audio resources."""
        with self._lock:
            self._stop_event.set()
            if self._proc is not None and self._proc.poll() is None:
                try:
                    self._proc.terminate()
                except OSError:
                    pass
            self._running = False

    def score_frame(self, pcm_bytes: bytes) -> float:
        """Run a single 16-bit PCM frame through the loaded ONNX wake-word session."""
        if self._session is None or len(pcm_bytes) < self.FRAME_BYTES:
            return 0.0
        samples = struct.unpack(f"<{self.FRAME_SAMPLES}h", pcm_bytes[: self.FRAME_BYTES])
        arr = np.asarray(samples, dtype=np.float32).reshape(1, -1) / 32768.0
        outputs = self._session.run(None, {self._input_name: arr})
        val = float(np.asarray(outputs[0]).flat[0])
        return max(0.0, min(1.0, val))

    def _loop(self, threshold: float, cooldown_sec: float) -> None:
        consecutive = 0
        last_trigger = 0.0
        try:
            assert self._proc is not None and self._proc.stdout is not None
            fd = self._proc.stdout.fileno()
            buf = bytearray()
            while not self._stop_event.is_set():
                chunk = os.read(fd, self.FRAME_BYTES)
                if not chunk:
                    break
                if self._paused:
                    buf.clear()
                    consecutive = 0
                    continue
                buf.extend(chunk)
                while len(buf) >= self.FRAME_BYTES:
                    frame = bytes(buf[: self.FRAME_BYTES])
                    del buf[: self.FRAME_BYTES]
                    score = self.score_frame(frame)
                    if score >= threshold:
                        consecutive += 1
                    else:
                        consecutive = 0
                    now = time.monotonic()
                    if consecutive >= self.REQUIRED_CONSECUTIVE and (now - last_trigger) >= cooldown_sec:
                        last_trigger = now
                        consecutive = 0
                        logger.info("Wake word detected (score=%.2f)", score)
                        if shiboken6.isValid(self):
                            self.wake_detected.emit(score)
        except Exception as exc:  # noqa: BLE001
            if not self._stop_event.is_set() and shiboken6.isValid(self):
                self.wake_error.emit(f"Wake-word detector stopped: {exc}")
        finally:
            with self._lock:
                self._proc = None
                self._running = False
