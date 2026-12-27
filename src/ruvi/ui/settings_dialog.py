"""Compact settings, intelligence provider, and privacy dialog for RŪVI."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ruvi.assistant.memory import PersistentMemoryStore
from ruvi.assistant.providers import (
    AntigravityAdapter,
    OllamaProvider,
    OpenAICompatibleProvider,
    ResearchProvider,
)
from ruvi.services.diagnostics import collect_diagnostics
from ruvi.settings import RuviSettings
from ruvi.ui.memory_dialog import MemoryDialog
from ruvi.ui.theme import SECONDARY_TEXT


class SettingsDialog(QDialog):
    """Tabbed settings dialog covering Appearance, Voice, Intelligence & Memory, and Behavior."""

    clear_conversation_requested = Signal()

    def __init__(
        self,
        settings: RuviSettings,
        mic_devices: list[str],
        memory_store: PersistentMemoryStore | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("RŪVI Settings")
        self.setMinimumWidth(440)
        self._settings = settings
        self._memory_store = memory_store or PersistentMemoryStore()

        layout = QVBoxLayout(self)
        tabs = QTabWidget()

        # --- Appearance Tab ---
        app_tab = QWidget()
        app_form = QFormLayout(app_tab)

        self.accent_combo = QComboBox()
        self.accent_combo.addItems(["lavender", "lilac", "rose", "silver"])
        current_accent = "lavender" if settings.accent == "cyan" else settings.accent
        self.accent_combo.setCurrentText(current_accent)

        self.intensity_slider = QSlider(Qt.Orientation.Horizontal)
        self.intensity_slider.setRange(0, 100)
        self.intensity_slider.setValue(int(settings.animation_intensity * 100))

        self.reduced_motion_cb = QCheckBox("Reduced motion (gentler animation, lower CPU)")
        self.reduced_motion_cb.setChecked(settings.reduced_motion)

        app_form.addRow("Accent token:", self.accent_combo)
        app_form.addRow("Animation intensity:", self.intensity_slider)
        app_form.addRow("", self.reduced_motion_cb)
        tabs.addTab(app_tab, "Appearance")

        # --- Voice Tab ---
        voice_tab = QWidget()
        voice_form = QFormLayout(voice_tab)
        diag = collect_diagnostics()

        self.voice_enabled_cb = QCheckBox("Enable spoken responses (TTS)")
        self.voice_enabled_cb.setChecked(settings.voice_enabled)

        self.volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setValue(int(settings.volume * 100))

        self.tts_combo = QComboBox()
        self.tts_combo.addItems(["auto", "piper", "spd-say"])
        self.tts_combo.setCurrentText(settings.tts_engine)

        self.mic_combo = QComboBox()
        self.mic_combo.addItem("default")
        for dev in mic_devices:
            if dev != "default":
                self.mic_combo.addItem(dev)
        self.mic_combo.setCurrentText(settings.mic_device)

        stt_status = f"Vosk ready ({diag.vosk_model_path.name})" if diag.vosk_model_path else "Vosk model missing"
        tts_status = (
            f"Piper ready ({diag.piper_model_path.name})"
            if diag.piper_model_path
            else ("spd-say fallback ready" if diag.has_spd_say else "No local TTS found")
        )
        stt_lbl = QLabel(stt_status)
        stt_lbl.setStyleSheet(f"color: {SECONDARY_TEXT}; font-size: 11px;")
        tts_lbl = QLabel(tts_status)
        tts_lbl.setStyleSheet(f"color: {SECONDARY_TEXT}; font-size: 11px;")

        voice_form.addRow("", self.voice_enabled_cb)
        voice_form.addRow("Speech volume:", self.volume_slider)
        voice_form.addRow("TTS engine:", self.tts_combo)
        voice_form.addRow("Microphone:", self.mic_combo)
        voice_form.addRow("STT status:", stt_lbl)
        voice_form.addRow("TTS status:", tts_lbl)
        tabs.addTab(voice_tab, "Voice")

        # --- Intelligence & Memory Tab ---
        ai_tab = QWidget()
        ai_form = QFormLayout(ai_tab)

        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["local", "auto", "advanced"])
        self.mode_combo.setCurrentText(settings.intelligence_mode)

        self.ollama_cb = QCheckBox("Enable local Ollama conversational AI")
        self.ollama_cb.setChecked(settings.ollama_enabled)

        self.ollama_model_edit = QLineEdit(settings.ollama_model)
        ollama_info = OllamaProvider(settings.ollama_url, settings.ollama_model).health_check()
        ollama_status = QLabel(ollama_info.detail)
        ollama_status.setWordWrap(True)
        ollama_status.setStyleSheet(f"color: {SECONDARY_TEXT}; font-size: 10.5px;")

        self.research_cb = QCheckBox("Enable Research provider (DuckDuckGo IA)")
        self.research_cb.setChecked(settings.research_enabled)
        res_info = ResearchProvider(settings.research_enabled).health_check()

        self.remote_cb = QCheckBox("Enable Advanced remote OpenAI-compatible API")
        self.remote_cb.setChecked(settings.remote_enabled)
        self.remote_endpoint_edit = QLineEdit(settings.remote_endpoint)
        self.remote_endpoint_edit.setPlaceholderText("https://api.example.com/v1")
        self.remote_model_edit = QLineEdit(settings.remote_model)
        self.remote_model_edit.setPlaceholderText("e.g. gpt-4o-mini (key via RUVI_ADVANCED_API_KEY env)")
        adv_info = OpenAICompatibleProvider(settings.remote_endpoint, settings.remote_model, enabled=settings.remote_enabled).health_check()

        self.confirm_remote_cb = QCheckBox("Confirm before sending context to remote/research")
        self.confirm_remote_cb.setChecked(settings.confirm_remote_escalation)

        ag_info = AntigravityAdapter().health_check()
        ag_lbl = QLabel(f"Antigravity: {ag_info.detail}")
        ag_lbl.setWordWrap(True)
        ag_lbl.setStyleSheet(f"color: {SECONDARY_TEXT}; font-size: 10px;")

        self.context_spin = QSpinBox()
        self.context_spin.setRange(2, 30)
        self.context_spin.setValue(settings.max_context_turns)

        self.persistent_mem_cb = QCheckBox("Enable user-approved persistent memory (SQLite)")
        self.persistent_mem_cb.setChecked(settings.persistent_memory_enabled)

        inspect_mem_btn = QPushButton("Inspect Saved Memories…")
        inspect_mem_btn.clicked.connect(self._open_memories)

        clear_btn = QPushButton("Clear Current Session")
        clear_btn.clicked.connect(self.clear_conversation_requested.emit)

        ai_form.addRow("Intelligence mode:", self.mode_combo)
        ai_form.addRow("", self.ollama_cb)
        ai_form.addRow("Local model:", self.ollama_model_edit)
        ai_form.addRow("Local status:", ollama_status)
        ai_form.addRow("", self.research_cb)
        ai_form.addRow("Research:", QLabel(res_info.detail))
        ai_form.addRow("", self.remote_cb)
        ai_form.addRow("Remote URL:", self.remote_endpoint_edit)
        ai_form.addRow("Remote model:", self.remote_model_edit)
        ai_form.addRow("Remote status:", QLabel(adv_info.detail))
        ai_form.addRow("", self.confirm_remote_cb)
        ai_form.addRow("Agent adapter:", ag_lbl)
        ai_form.addRow("Context turns:", self.context_spin)
        ai_form.addRow("", self.persistent_mem_cb)
        ai_form.addRow("", inspect_mem_btn)
        ai_form.addRow("", clear_btn)
        tabs.addTab(ai_tab, "Intelligence")

        # --- Behavior & Privacy Tab ---
        beh_tab = QWidget()
        beh_form = QFormLayout(beh_tab)

        self.wake_word_cb = QCheckBox("Wake word 'Hey RŪVI' (disabled; push-to-talk default)")
        self.wake_word_cb.setChecked(settings.wake_word_enabled)
        self.wake_word_cb.setEnabled(False)

        self.save_history_cb = QCheckBox("Save session transcript locally")
        self.save_history_cb.setChecked(settings.save_history)

        self.start_min_cb = QCheckBox("Start minimized (when tray is available)")
        self.start_min_cb.setChecked(settings.start_minimized)

        self.confirm_app_cb = QCheckBox("Require confirmation before opening apps")
        self.confirm_app_cb.setChecked(settings.confirm_app_launch)

        self.confirm_sys_cb = QCheckBox("Require confirmation before system changes")
        self.confirm_sys_cb.setChecked(settings.confirm_system_changes)

        self.verbosity_combo = QComboBox()
        self.verbosity_combo.addItems(["concise", "detailed"])
        self.verbosity_combo.setCurrentText(settings.verbosity)

        wayland_note = QLabel(
            "COSMIC Wayland note: Bind a global shortcut in\n"
            "COSMIC Settings → Keyboard → Custom Shortcuts → ruvi-desktop/scripts/run.sh"
        )
        wayland_note.setWordWrap(True)
        wayland_note.setStyleSheet(f"color: {SECONDARY_TEXT}; font-size: 10.5px;")

        beh_form.addRow("", self.wake_word_cb)
        beh_form.addRow("", self.save_history_cb)
        beh_form.addRow("", self.start_min_cb)
        beh_form.addRow("", self.confirm_app_cb)
        beh_form.addRow("", self.confirm_sys_cb)
        beh_form.addRow("Verbosity:", self.verbosity_combo)
        beh_form.addRow("Global shortcut:", wayland_note)
        tabs.addTab(beh_tab, "Behavior")

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        cancel_btn = QPushButton("Cancel")
        save_btn = QPushButton("Save")
        cancel_btn.clicked.connect(self.reject)
        save_btn.clicked.connect(self.accept)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)

        layout.addWidget(tabs)
        layout.addLayout(btn_row)

    def _open_memories(self) -> None:
        dlg = MemoryDialog(self._memory_store, self)
        dlg.exec()

    def apply_to_settings(self) -> RuviSettings:
        """Return updated RuviSettings from dialog controls."""
        self._settings.accent = self.accent_combo.currentText()
        self._settings.animation_intensity = self.intensity_slider.value() / 100.0
        self._settings.reduced_motion = self.reduced_motion_cb.isChecked()
        self._settings.voice_enabled = self.voice_enabled_cb.isChecked()
        self._settings.volume = self.volume_slider.value() / 100.0
        self._settings.tts_engine = self.tts_combo.currentText()
        self._settings.mic_device = self.mic_combo.currentText()
        self._settings.intelligence_mode = self.mode_combo.currentText()
        self._settings.ollama_enabled = self.ollama_cb.isChecked()
        self._settings.ollama_model = self.ollama_model_edit.text().strip() or "qwen2.5:1.5b"
        self._settings.research_enabled = self.research_cb.isChecked()
        self._settings.confirm_remote_escalation = self.confirm_remote_cb.isChecked()
        self._settings.remote_enabled = self.remote_cb.isChecked()
        self._settings.remote_endpoint = self.remote_endpoint_edit.text().strip()
        self._settings.remote_model = self.remote_model_edit.text().strip()
        self._settings.max_context_turns = self.context_spin.value()
        self._settings.persistent_memory_enabled = self.persistent_mem_cb.isChecked()
        self._settings.save_history = self.save_history_cb.isChecked()
        self._settings.start_minimized = self.start_min_cb.isChecked()
        self._settings.confirm_app_launch = self.confirm_app_cb.isChecked()
        self._settings.confirm_system_changes = self.confirm_sys_cb.isChecked()
        self._settings.verbosity = self.verbosity_combo.currentText()
        return self._settings
