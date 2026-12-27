"""Local Text-to-Speech output with Piper neural voice and spd-say fallback."""

from __future__ import annotations

import os
import shutil
import struct
import subprocess
import tempfile
import threading
import time
import wave
from pathlib import Path

import shiboken6
from PySide6.QtCore import QObject, Signal

from ruvi.audio.input import compute_pcm16_rms
from ruvi.services.diagnostics import find_piper_model


class SpeechOutput(QObject):
    """Non-blocking local TTS player with real-time playback energy."""

    playback_started = Signal()
    playback_finished = Signal()
    playback_failed = Signal(str)
    energy_level = Signal(float)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._lock = threading.Lock()
        self._proc: subprocess.Popen[bytes] | None = None
        self._stop_event = threading.Event()
        self._is_speaking = False
        self._piper_voice = None
        self._piper_model_path: Path | None = None

    @property
    def is_speaking(self) -> bool:
        return self._is_speaking

    def speak(self, text: str, engine: str = "auto", volume: float = 0.85) -> None:
        """Speak text asynchronously without blocking the UI thread."""
        clean = text.strip()
        if not clean:
            return
        self.stop()
        stop_ev = threading.Event()
        with self._lock:
            self._stop_event = stop_ev
        thread = threading.Thread(
            target=self._speak_worker,
            args=(clean, engine, max(0.0, min(1.0, volume)), stop_ev),
            daemon=True,
            name="ruvi-tts-worker",
        )
        thread.start()

    def stop(self) -> None:
        """Interrupt active speech playback immediately."""
        with self._lock:
            self._stop_event.set()
            if self._proc is not None and self._proc.poll() is None:
                try:
                    self._proc.terminate()
                except OSError:
                    pass
        if shutil.which("spd-say") is not None:
            try:
                subprocess.run(["spd-say", "-C"], timeout=1, check=False, capture_output=True)
            except (OSError, subprocess.SubprocessError):
                pass

    def _safe_emit(self, signal, *args) -> None:
        if shiboken6.isValid(self):
            signal.emit(*args)

    def _ensure_piper(self, model_path: Path):
        if self._piper_voice is None or self._piper_model_path != model_path:
            try:
                from piper_tts import PiperVoice  # noqa: PLC0415
            except ImportError:
                from piper import PiperVoice  # noqa: PLC0415

            self._piper_voice = PiperVoice.load(str(model_path))
            self._piper_model_path = model_path
        return self._piper_voice

    def _speak_worker(self, text: str, engine: str, volume: float, stop_ev: threading.Event) -> None:
        if stop_ev.is_set():
            return
        piper_model = find_piper_model()
        if engine == "piper" and (piper_model is None or shutil.which("paplay") is None):
            self._safe_emit(self.playback_failed, "Piper TTS model or paplay is unavailable.")
            return

        use_piper = (
            engine in ("auto", "piper")
            and piper_model is not None
            and shutil.which("paplay") is not None
        )
        if use_piper:
            try:
                self._run_piper(text, piper_model, volume, stop_ev)
                return
            except Exception as exc:  # noqa: BLE001
                if engine == "piper":
                    self._safe_emit(self.playback_failed, f"Piper TTS failed: {exc}")
                    return

        if not stop_ev.is_set() and shutil.which("spd-say") is not None:
            self._run_spd_say(text, volume, stop_ev)
        elif not stop_ev.is_set():
            self._safe_emit(
                self.playback_failed,
                "No local TTS engine available (install Piper voice or speech-dispatcher).",
            )

    def _run_piper(self, text: str, model_path: Path, volume: float, stop_ev: threading.Event) -> None:
        voice = self._ensure_piper(model_path)
        if stop_ev.is_set():
            return

        fd, tmp_name = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
        try:
            with wave.open(tmp_name, "wb") as wf:
                voice.synthesize_wav(text, wf)

            with wave.open(tmp_name, "rb") as rf:
                sample_rate = rf.getframerate()
                n_channels = rf.getnchannels()
                raw_pcm = rf.readframes(rf.getnframes())

            if stop_ev.is_set():
                return

            # Keep unscaled PCM for visual energy so lower volume still animates clearly
            visual_pcm = raw_pcm
            if volume < 0.99 and raw_pcm:
                count = len(raw_pcm) // 2
                samples = struct.unpack(f"<{count}h", raw_pcm[: count * 2])
                scaled = [max(-32768, min(32767, int(s * volume))) for s in samples]
                playback_pcm = struct.pack(f"<{count}h", *scaled)
                with wave.open(tmp_name, "wb") as wf:
                    wf.setnchannels(n_channels)
                    wf.setsampwidth(2)
                    wf.setframerate(sample_rate)
                    wf.writeframes(playback_pcm)

            with self._lock:
                if stop_ev.is_set():
                    return
                self._is_speaking = True
                self._proc = subprocess.Popen(
                    ["paplay", tmp_name],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                )

            self._safe_emit(self.playback_started)
            bytes_per_sec = max(1, sample_rate * n_channels * 2)
            chunk_bytes = max(320, int(bytes_per_sec * 0.05))
            start_t = time.monotonic()
            pipewire_latency_sec = 0.12

            try:
                while not stop_ev.is_set() and self._proc.poll() is None:
                    elapsed = max(0.0, (time.monotonic() - start_t) - pipewire_latency_sec)
                    offset = int(elapsed * bytes_per_sec)
                    offset -= offset % 2
                    if offset < len(visual_pcm):
                        chunk = visual_pcm[offset : offset + chunk_bytes]
                        self._safe_emit(self.energy_level, compute_pcm16_rms(chunk))
                    else:
                        self._safe_emit(self.energy_level, 0.0)
                    time.sleep(0.04)
                rc = self._proc.wait(timeout=2)
                if rc != 0 and not stop_ev.is_set():
                    self._safe_emit(self.playback_failed, f"Audio playback failed (paplay exited {rc}).")
            finally:
                with self._lock:
                    self._proc = None
                    self._is_speaking = False
                self._safe_emit(self.energy_level, 0.0)
                self._safe_emit(self.playback_finished)
        finally:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass

    def _run_spd_say(self, text: str, volume: float, stop_ev: threading.Event) -> None:
        spd_vol = int((volume * 200) - 100)  # spd-say expects -100..100
        cmd = ["spd-say", "--wait", "-r", "-10", "-p", "10", "-i", str(spd_vol), text]
        try:
            with self._lock:
                if stop_ev.is_set():
                    return
                self._is_speaking = True
                self._proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                )
            self._safe_emit(self.playback_started)
            tick = 0
            while not stop_ev.is_set() and self._proc.poll() is None:
                self._safe_emit(self.energy_level, 0.35 + 0.2 * ((tick % 4) / 3.0))
                tick += 1
                time.sleep(0.08)
            rc = self._proc.wait(timeout=2)
            if rc != 0 and not stop_ev.is_set():
                self._safe_emit(self.playback_failed, f"Speech output failed (spd-say exited {rc}).")
        except Exception as exc:  # noqa: BLE001
            self._safe_emit(self.playback_failed, f"Speech output error: {exc}")
        finally:
            with self._lock:
                self._proc = None
                self._is_speaking = False
            self._safe_emit(self.energy_level, 0.0)
            self._safe_emit(self.playback_finished)
