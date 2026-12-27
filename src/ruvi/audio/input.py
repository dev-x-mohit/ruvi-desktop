"""Real PipeWire/PulseAudio microphone capture via parecord."""

from __future__ import annotations

import logging
import math
import os
import shutil
import struct
import subprocess
import threading
import time

import shiboken6
from PySide6.QtCore import QObject, Signal

logger = logging.getLogger("ruvi.audio.input")


def list_input_devices() -> list[str]:
    """Discover non-monitor audio input sources via pactl."""
    if shutil.which("pactl") is None:
        return []
    try:
        proc = subprocess.run(
            ["pactl", "list", "short", "sources"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        if proc.returncode != 0:
            return []
        devices: list[str] = []
        for line in proc.stdout.splitlines():
            parts = line.split("\t")
            if len(parts) >= 2:
                name = parts[1].strip()
                if name and not name.endswith(".monitor"):
                    devices.append(name)
        return devices
    except (OSError, subprocess.SubprocessError):
        return []


def compute_pcm16_rms(chunk: bytes) -> float:
    """Compute normalized RMS energy (0.0 .. 1.0) for 16-bit signed PCM."""
    sample_count = len(chunk) // 2
    if sample_count == 0:
        return 0.0
    samples = struct.unpack(f"<{sample_count}h", chunk[: sample_count * 2])
    sq_sum = sum(s * s for s in samples)
    rms = math.sqrt(sq_sum / sample_count) / 32768.0
    # Boost quiet speech slightly into a pleasant 0..1 visual range
    return min(1.0, rms * 4.5)


class AudioRecorder(QObject):
    """Bounded, cancellable push-to-talk audio recorder using parecord."""

    energy_level = Signal(float)
    recording_finished = Signal(bytes)
    recording_cancelled = Signal()
    recording_failed = Signal(str)

    SAMPLE_RATE = 16000
    CHANNELS = 1
    CHUNK_BYTES = 1600  # 50 ms at 16 kHz, 16-bit mono

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._lock = threading.Lock()
        self._proc: subprocess.Popen[bytes] | None = None
        self._thread: threading.Thread | None = None
        self._stop_flag = False
        self._cancel_flag = False
        self._is_recording = False

    @property
    def is_recording(self) -> bool:
        return self._is_recording

    @staticmethod
    def is_backend_available() -> bool:
        return shutil.which("parecord") is not None

    def start(self, device: str = "default", max_seconds: int = 15) -> bool:
        """Start capturing microphone audio in a background thread."""
        with self._lock:
            if self._is_recording:
                return False
            if not self.is_backend_available():
                self.recording_failed.emit("Audio capture backend 'parecord' was not found.")
                return False

            cmd = [
                "parecord",
                f"--rate={self.SAMPLE_RATE}",
                f"--channels={self.CHANNELS}",
                "--format=s16le",
                "--raw",
                "--latency-msec=50",
            ]
            if device and device != "default":
                cmd.append(f"--device={device}")

            try:
                self._proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                )
            except OSError as exc:
                self._proc = None
                self.recording_failed.emit(f"Could not open microphone: {exc}")
                return False

            self._stop_flag = False
            self._cancel_flag = False
            self._is_recording = True
            self._thread = threading.Thread(
                target=self._capture_loop,
                args=(max_seconds,),
                daemon=True,
                name="ruvi-mic-capture",
            )
            self._thread.start()
            return True

    def stop(self) -> None:
        """Finish recording and emit captured PCM audio."""
        with self._lock:
            if not self._is_recording:
                return
            self._stop_flag = True

    def cancel(self) -> None:
        """Abort recording and discard captured audio."""
        with self._lock:
            if not self._is_recording:
                return
            self._cancel_flag = True
            self._stop_flag = True
            self._terminate_proc()

    def _terminate_proc(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            try:
                self._proc.terminate()
            except OSError:
                pass

    def _capture_loop(self, max_seconds: int) -> None:
        chunks: list[bytes] = []
        pending_byte = b""
        started = time.monotonic()
        stop_deadline: float | None = None
        err_msg = ""

        try:
            assert self._proc is not None and self._proc.stdout is not None
            fd = self._proc.stdout.fileno()
            while True:
                now = time.monotonic()
                if self._cancel_flag:
                    break
                if self._stop_flag:
                    if stop_deadline is None:
                        # Allow parecord ~120 ms to flush the tail of the utterance.
                        stop_deadline = now + 0.12
                    if now >= stop_deadline:
                        self._terminate_proc()
                        break
                elif now - started >= max_seconds:
                    self._stop_flag = True
                    self._terminate_proc()
                    break

                data = os.read(fd, self.CHUNK_BYTES)
                if not data:
                    break
                if pending_byte:
                    data = pending_byte + data
                    pending_byte = b""
                if len(data) % 2 != 0:
                    pending_byte = data[-1:]
                    data = data[:-1]
                if not data:
                    continue
                chunks.append(data)
                if shiboken6.isValid(self):
                    self.energy_level.emit(compute_pcm16_rms(data))

            rc = self._proc.wait(timeout=2)
            if not self._stop_flag and rc != 0 and self._proc.stderr is not None:
                stderr_txt = self._proc.stderr.read().decode("utf-8", errors="replace").strip()
                err_msg = stderr_txt or f"parecord exited with code {rc}"
        except Exception as exc:  # noqa: BLE001
            err_msg = str(exc)
        finally:
            if self._proc is not None:
                for stream in (self._proc.stdout, self._proc.stderr):
                    if stream is not None:
                        try:
                            stream.close()
                        except OSError:
                            pass
            with self._lock:
                self._proc = None
                self._is_recording = False

        total_bytes = sum(len(c) for c in chunks)
        elapsed_sec = time.monotonic() - started
        logger.info(
            "Mic capture ended: %.2fs, %d bytes, cancelled=%s",
            elapsed_sec,
            total_bytes,
            self._cancel_flag,
        )
        if not shiboken6.isValid(self):
            return
        self.energy_level.emit(0.0)
        if self._cancel_flag:
            self.recording_cancelled.emit()
        elif err_msg and not chunks:
            self.recording_failed.emit(f"Microphone capture failed: {err_msg}")
        else:
            self.recording_finished.emit(b"".join(chunks))
