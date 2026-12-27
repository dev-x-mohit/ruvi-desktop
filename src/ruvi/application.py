"""Application controller wiring UI, microphone, STT, TTS, and async assistant engine."""

from __future__ import annotations

import logging
import sys
import threading
from pathlib import Path
from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication

from ruvi.audio.input import AudioRecorder, list_input_devices
from ruvi.audio.output import SpeechOutput
from ruvi.audio.speech import SpeechRecognizer
from ruvi.audio.wake_word import WakeWordDetector
from ruvi.assistant.conversation import ConversationManager
from ruvi.assistant.engine import AssistantEngine, AssistantReply
from ruvi.services.event_bus import CompanionState, EventBus
from ruvi.settings import SettingsManager
from ruvi.ui.main_window import MainWindow
from ruvi.ui.settings_dialog import SettingsDialog

logger = logging.getLogger("ruvi.application")


class _WorkerBridge(QObject):
    """Marshals background assistant replies safely onto the Qt main thread."""

    reply_ready = Signal(int, object)


class RuviApplication:
    """Top-level application coordinator for RŪVI."""

    def __init__(self, argv: list[str] | None = None, demo_states: bool = False) -> None:
        inst_fn = getattr(QApplication, "instance", None)
        self.qt_app = (inst_fn() if callable(inst_fn) else None) or QApplication(argv or sys.argv)
        self.qt_app.setApplicationName("RŪVI")
        self.qt_app.setDesktopFileName("ruvi-desktop")

        self.settings_mgr = SettingsManager()
        self.bus = EventBus()
        self.window = MainWindow(self.bus, self.settings_mgr)
        self._demo_states = demo_states

        self.recorder = AudioRecorder(self.window)
        self.recognizer = SpeechRecognizer(self.window)
        self.tts = SpeechOutput(self.window)
        self.wake_detector = WakeWordDetector(self.window)
        self.conversation = ConversationManager(max_turns=self.settings_mgr.settings.max_context_turns)
        self.engine = AssistantEngine()

        self._bridge = _WorkerBridge(self.window)
        self._bridge.reply_ready.connect(self._on_reply_ready)
        self._state = CompanionState.IDLE
        self._request_seq = 0
        self._tts_seq = 0
        self._processing = False

        self._wire_signals()
        self._check_initial_audio()
        self._sync_wake_word()

    def _wire_signals(self) -> None:
        self.window.controls.text_submitted.connect(self._on_user_text)
        self.window.controls.mic_toggled.connect(self._on_mic_toggled)
        self.window.controls.stop_requested.connect(self._on_stop_requested)
        self.window.mute_button.clicked.connect(self._toggle_voice)
        self.window.settings_requested.connect(self._open_settings)
        self.window.confirm_action.connect(self._on_confirm_action)
        self.window.cancel_action.connect(self._on_cancel_action)
        self.window.quit_requested.connect(self.shutdown)

        self.recorder.energy_level.connect(self.bus.mic_energy)
        self.recorder.recording_finished.connect(self._on_recording_finished)
        self.recorder.recording_cancelled.connect(self._on_recording_cancelled)
        self.recorder.recording_failed.connect(self._on_audio_error)

        self.recognizer.transcription_ready.connect(self._on_transcription_ready)
        self.recognizer.transcription_failed.connect(self._on_audio_error)

        self.tts.playback_started.connect(self._on_tts_started)
        self.tts.playback_finished.connect(self._on_tts_finished)
        self.tts.playback_failed.connect(self._on_tts_failed)
        self.tts.energy_level.connect(self.bus.tts_energy)

        self.wake_detector.wake_detected.connect(self._on_wake_detected)
        self.wake_detector.wake_error.connect(self._on_wake_error)

    def _check_initial_audio(self) -> None:
        if not self.recorder.is_backend_available():
            self.window.controls.set_mic_available(False, "parecord not found")
            self.bus.transcript_message.emit(
                "system",
                "Audio capture backend (parecord) not found. Text input remains active.",
            )
            return

        devices = list_input_devices()
        if not devices:
            self.bus.transcript_message.emit(
                "system",
                "No active microphone source detected right now. You can still type commands.",
            )
        if not self.recognizer.is_model_available():
            self.bus.transcript_message.emit(
                "system",
                "Vosk speech model not installed yet. Run scripts/download-models.sh for voice input.",
            )

    def _set_state(self, state: CompanionState, label: str) -> None:
        if state != self._state:
            logger.info("State transition: %s -> %s (%s)", self._state.value, state.value, label)
            self._state = state
        self.wake_detector.set_paused(state != CompanionState.IDLE)
        self.bus.state_changed.emit(state.value, label)

    def _sync_wake_word(self) -> None:
        s = self.settings_mgr.settings
        if s.wake_word_enabled:
            path = Path(s.wake_word_model_path) if s.wake_word_model_path else None
            self.wake_detector.start(
                model_path=path,
                device=s.mic_device,
                threshold=s.wake_word_threshold,
                cooldown_sec=s.wake_word_cooldown_sec,
            )
        else:
            self.wake_detector.stop()

    def _on_wake_detected(self, _: float) -> None:
        if self._state == CompanionState.IDLE and not self.recorder.is_recording and not self._processing:
            self._on_mic_toggled()

    def _on_wake_error(self, message: str) -> None:
        self.bus.transcript_message.emit("error", message)

    def _schedule_idle(self, delay_ms: int = 1200) -> None:
        def _reset() -> None:
            if not self.recorder.is_recording and not self.tts.is_speaking and not self._processing:
                self._set_state(CompanionState.IDLE, "Idle")

        QTimer.singleShot(delay_ms, _reset)

    def _on_mic_toggled(self) -> None:
        if self.recorder.is_recording:
            self.recorder.stop()
            self.window.controls.set_recording(False)
            self._set_state(CompanionState.TRANSCRIBING, "Transcribing…")
            return

        if self._processing:
            return

        if self.tts.is_speaking:
            self.tts.stop()

        if not self.recognizer.is_model_available():
            self._on_audio_error(
                "Vosk speech model is missing. Run scripts/download-models.sh to enable voice input."
            )
            return

        s = self.settings_mgr.settings
        started = self.recorder.start(device=s.mic_device, max_seconds=s.max_record_seconds)
        if started:
            self.window.controls.set_recording(True)
            self._set_state(CompanionState.LISTENING, "Listening…")

    def _on_stop_requested(self) -> None:
        did_anything = False
        if self.recorder.is_recording:
            self.recorder.cancel()
            self.window.controls.set_recording(False)
            did_anything = True
        if self.tts.is_speaking:
            self._tts_seq += 1
            self.tts.stop()
            did_anything = True
        if self._processing:
            self._request_seq += 1
            self._processing = False
            self.engine.cancel_active()
            did_anything = True
        self.recognizer.cancel()
        if self.conversation.pending is not None:
            self.conversation.pending = None
            self.bus.confirmation_cleared.emit()
            did_anything = True
        if did_anything:
            self._set_state(CompanionState.CANCELLING, "Cancelling…")
            self._schedule_idle(500)

    def _on_recording_finished(self, pcm_bytes: bytes) -> None:
        self.window.controls.set_recording(False)
        if not pcm_bytes:
            self._on_audio_error("No audio was captured from the microphone.")
            return
        self._set_state(CompanionState.TRANSCRIBING, "Transcribing…")
        self.recognizer.transcribe_async(pcm_bytes)

    def _on_recording_cancelled(self) -> None:
        self.window.controls.set_recording(False)
        self._set_state(CompanionState.IDLE, "Idle")

    def _on_transcription_ready(self, text: str) -> None:
        if not text:
            self.bus.transcript_message.emit("system", "No speech recognized. Please try again.")
            self._set_state(CompanionState.IDLE, "Idle")
            return
        self._on_user_text(text)

    def _on_audio_error(self, message: str) -> None:
        self.window.controls.set_recording(False)
        self.bus.transcript_message.emit("error", message)
        self._set_state(CompanionState.ERROR, "Audio Error")
        self._schedule_idle(2400)

    def _on_user_text(self, text: str) -> None:
        if self._processing:
            self.bus.transcript_message.emit("system", "Still processing previous request…")
            return
        s = self.settings_mgr.settings
        self.conversation.add_turn("user", text, persist=s.save_history)
        self.bus.transcript_message.emit("user", text)
        self._set_state(CompanionState.THINKING, "Thinking…")

        self._request_seq += 1
        seq = self._request_seq
        self._processing = True

        def _worker() -> None:
            reply = self.engine.process(text, s, self.conversation)
            self._bridge.reply_ready.emit(seq, reply)

        threading.Thread(target=_worker, daemon=True, name="ruvi-assistant-worker").start()

    def _on_reply_ready(self, seq: int, reply: AssistantReply) -> None:
        if seq != self._request_seq:
            return
        self._processing = False
        self._handle_reply(reply)

    def _handle_reply(self, reply: AssistantReply) -> None:
        s = self.settings_mgr.settings
        if reply.ui_command == "clear_conversation":
            self.conversation.clear()
            self.window.transcript.clear()
            self.bus.confirmation_cleared.emit()
            self._set_state(CompanionState.SUCCESS, "Cleared")
            self._schedule_idle(1000)
            return

        if reply.ui_command == "stop_speech":
            self.tts.stop()
        elif reply.ui_command == "cancel":
            self._on_stop_requested()
        elif reply.ui_command == "mute_ruvi":
            s.voice_enabled = False
            self.settings_mgr.save()
            self.window.update_voice_toggle(False)
            self.tts.stop()
        elif reply.ui_command == "unmute_ruvi":
            s.voice_enabled = True
            self.settings_mgr.save()
            self.window.update_voice_toggle(True)
        elif reply.ui_command == "open_settings":
            QTimer.singleShot(50, self._open_settings)
        elif reply.ui_command == "minimize_window":
            QTimer.singleShot(100, self.window.showMinimized)

        role = "assistant" if reply.success else "error"
        self.conversation.add_turn(
            role,
            reply.text,
            persist=s.save_history,
            tool_name=reply.tool_name,
            tool_args=reply.tool_args,
            tool_success=reply.tool_success,
        )
        self.bus.transcript_message.emit(role, reply.text)

        if reply.pending_confirmation is not None:
            self.conversation.pending = reply.pending_confirmation
            self.bus.confirmation_requested.emit(
                reply.pending_confirmation.confirmation_id,
                reply.pending_confirmation.title,
                reply.pending_confirmation.details,
            )
            self._set_state(CompanionState.THINKING, "Awaiting Confirm")

        if reply.speak and s.voice_enabled:
            self._tts_seq += 1
            self.tts.speak(reply.text, engine=s.tts_engine, volume=s.volume)
        elif reply.pending_confirmation is None:
            if reply.success:
                self._set_state(CompanionState.SUCCESS, "Done")
                self._schedule_idle(1100)
            else:
                self._set_state(CompanionState.ERROR, "Notice")
                self._schedule_idle(2000)

    def _on_confirm_action(self, confirmation_id: str) -> None:
        pending = self.conversation.pending
        self.bus.confirmation_cleared.emit()
        self.conversation.pending = None
        if pending is None or pending.confirmation_id != confirmation_id:
            self.bus.transcript_message.emit("error", "Confirmation expired or did not match.")
            return

        res = self.engine.execute_confirmed(pending, s := self.settings_mgr.settings, self.conversation)
        role = "assistant" if res.success else "error"
        self.conversation.add_turn(
            role,
            res.message,
            persist=s.save_history,
            tool_name=pending.action_id,
            tool_args=pending.args,
            tool_success=res.success,
        )
        self.bus.transcript_message.emit(role, res.message)
        if s.voice_enabled:
            self.tts.speak(res.message, engine=s.tts_engine, volume=s.volume)
        else:
            self._set_state(
                CompanionState.SUCCESS if res.success else CompanionState.ERROR,
                "Done" if res.success else "Failed",
            )
            self._schedule_idle(1400)

    def _on_cancel_action(self, _: str) -> None:
        self.conversation.pending = None
        self.bus.confirmation_cleared.emit()
        self.bus.transcript_message.emit("system", "Action cancelled.")
        self._set_state(CompanionState.IDLE, "Idle")

    def _on_tts_started(self) -> None:
        if self._state != CompanionState.CANCELLING:
            self._set_state(CompanionState.SPEAKING, "Speaking")

    def _on_tts_finished(self) -> None:
        if (
            self._state == CompanionState.SPEAKING
            and not self.recorder.is_recording
            and not self._processing
        ):
            self._set_state(CompanionState.IDLE, "Idle")

    def _on_tts_failed(self, message: str) -> None:
        self.bus.transcript_message.emit("system", f"TTS notice: {message}")
        if not self._processing:
            self._set_state(CompanionState.IDLE, "Idle")

    def _toggle_voice(self) -> None:
        s = self.settings_mgr.settings
        s.voice_enabled = not s.voice_enabled
        self.settings_mgr.save()
        self.window.update_voice_toggle(s.voice_enabled)
        if not s.voice_enabled:
            self.tts.stop()

    def _open_settings(self) -> None:
        dlg = SettingsDialog(
            self.settings_mgr.settings,
            list_input_devices(),
            self.engine.memory_store,
            self.window,
        )
        dlg.clear_conversation_requested.connect(self._clear_from_settings)
        if dlg.exec():
            dlg.apply_to_settings()
            self.conversation.memory.set_max_turns(self.settings_mgr.settings.max_context_turns)
            self.settings_mgr.save()
            self.window.apply_settings()

    def _clear_from_settings(self) -> None:
        self.conversation.clear()
        self.window.transcript.clear()

    def run(self) -> int:
        if not self.settings_mgr.settings.start_minimized:
            self.window.show()
        if self._demo_states:
            self._run_state_demo()
        return self.qt_app.exec()

    def _run_state_demo(self) -> None:
        states = [
            (CompanionState.IDLE, "Idle"),
            (CompanionState.LISTENING, "Listening…"),
            (CompanionState.THINKING, "Thinking…"),
            (CompanionState.SPEAKING, "Speaking"),
            (CompanionState.SUCCESS, "Done"),
            (CompanionState.ERROR, "Error"),
            (CompanionState.PAUSED, "Paused"),
            (CompanionState.IDLE, "Idle"),
        ]
        idx = {"i": 0}

        def advance() -> None:
            st, label = states[idx["i"] % len(states)]
            self.bus.state_changed.emit(st.value, label)
            self.bus.mic_energy.emit(0.65 if st in (CompanionState.LISTENING, CompanionState.SPEAKING) else 0.0)
            idx["i"] += 1

        timer = QTimer(self.window)
        timer.setInterval(900)
        timer.timeout.connect(advance)
        timer.start()
        self._demo_timer = timer

    def shutdown(self) -> None:
        """Stop all active audio/STT/TTS/LLM/wake-word workers cleanly on exit."""
        self._request_seq += 1
        self._tts_seq += 1
        self._processing = False
        self.wake_detector.stop()
        self.engine.cancel_active()
        self.recorder.cancel()
        self.recognizer.cancel()
        self.tts.stop()
        self.qt_app.quit()
