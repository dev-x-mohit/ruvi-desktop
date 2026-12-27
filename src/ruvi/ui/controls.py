"""Luminous voice control, minimal text input, and confirmation banner."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ruvi.ui.theme import MOON_LAVENDER, SECONDARY_TEXT, WARM_PEARL


class ConfirmBanner(QFrame):
    """Explicit action confirmation banner styled in Moonlit Luxury."""

    confirmed = Signal(str)
    cancelled = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ConfirmBanner")
        self._action_id = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(6)

        self._title = QLabel()
        self._title.setStyleSheet(
            f"color: {MOON_LAVENDER}; font-weight: 600; font-size: 11.5px; letter-spacing: 0.8px;"
        )
        self._details = QLabel()
        self._details.setWordWrap(True)
        self._details.setStyleSheet(f"color: {WARM_PEARL}; font-size: 12px;")

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.addStretch(1)

        self._cancel_btn = QPushButton("Cancel")
        self._confirm_btn = QPushButton("Confirm")
        self._confirm_btn.setStyleSheet(
            "QPushButton { background-color: rgba(184, 163, 255, 38); "
            "border: 1px solid #B8A3FF; color: #FFF0E7; font-weight: 600; }"
        )

        self._cancel_btn.clicked.connect(lambda: self.cancelled.emit(self._action_id))
        self._confirm_btn.clicked.connect(lambda: self.confirmed.emit(self._action_id))

        btn_row.addWidget(self._cancel_btn)
        btn_row.addWidget(self._confirm_btn)

        layout.addWidget(self._title)
        layout.addWidget(self._details)
        layout.addLayout(btn_row)
        self.hide()

    def show_request(self, action_id: str, title: str, details: str) -> None:
        """Display a specific pending action for explicit user approval."""
        self._action_id = action_id
        self._title.setText(f"CONFIRM  ·  {title.upper()}")
        self._details.setText(details)
        self.show()

    def clear_request(self) -> None:
        """Hide and reset the confirmation banner."""
        self._action_id = ""
        self.hide()


class ControlsBar(QWidget):
    """Minimal interaction bar with editorial text input and luminous voice orb."""

    text_submitted = Signal(str)
    mic_toggled = Signal()
    stop_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._recording = False

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(9)

        # Minimal text input row (hidden in compact mode)
        self._input_container = QWidget()
        input_row = QHBoxLayout(self._input_container)
        input_row.setContentsMargins(0, 0, 0, 0)
        input_row.setSpacing(8)

        self.input_field = QLineEdit()
        self.input_field.setObjectName("CommandInput")
        self.input_field.setPlaceholderText("Whisper a command or ask RŪVI…")
        self.input_field.setAccessibleName("Command input")
        self.input_field.returnPressed.connect(self._on_submit)

        self.send_btn = QPushButton("Send")
        self.send_btn.setAccessibleName("Send command")
        self.send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.send_btn.clicked.connect(self._on_submit)

        input_row.addWidget(self.input_field, 1)
        input_row.addWidget(self.send_btn)

        # Luminous voice + stop row
        voice_row = QHBoxLayout()
        voice_row.setSpacing(8)

        self.mic_btn = QPushButton("☾  Click to Speak")
        self.mic_btn.setObjectName("MicButton")
        self.mic_btn.setAccessibleName("Microphone push-to-talk")
        self.mic_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mic_btn.setProperty("recording", "false")
        self.mic_btn.clicked.connect(self.mic_toggled.emit)

        self.stop_btn = QPushButton("Stop")
        self.stop_btn.setObjectName("StopButton")
        self.stop_btn.setAccessibleName("Stop or cancel current operation")
        self.stop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stop_btn.setToolTip("Stop recording, speech, or current action (Esc)")
        self.stop_btn.clicked.connect(self.stop_requested.emit)

        self.hint_label = QLabel("Ctrl+Space voice  ·  Ctrl+M compact  ·  Esc stop")
        self.hint_label.setStyleSheet(
            f"color: {SECONDARY_TEXT}; font-size: 10px; letter-spacing: 0.6px;"
        )

        voice_row.addWidget(self.mic_btn, 1)
        voice_row.addWidget(self.stop_btn)

        root.addWidget(self._input_container)
        root.addLayout(voice_row)
        root.addWidget(self.hint_label, 0, Qt.AlignmentFlag.AlignCenter)

    def set_compact(self, compact: bool) -> None:
        """Toggle between compact (voice-only) and expanded controls."""
        self._input_container.setVisible(not compact)
        self.hint_label.setVisible(not compact)

    def _on_submit(self) -> None:
        text = self.input_field.text().strip()
        if text:
            self.input_field.clear()
            self.text_submitted.emit(text)

    def set_recording(self, recording: bool) -> None:
        """Update luminous microphone control state."""
        self._recording = recording
        self.mic_btn.setProperty("recording", "true" if recording else "false")
        self.mic_btn.setText("◉  Listening… Click to Finish" if recording else "☾  Click to Speak")
        self.mic_btn.style().unpolish(self.mic_btn)
        self.mic_btn.style().polish(self.mic_btn)

    def set_mic_available(self, available: bool, reason: str = "") -> None:
        """Enable/disable mic button when audio capture is unavailable."""
        self.mic_btn.setEnabled(available)
        if not available and reason:
            self.mic_btn.setToolTip(reason)
            self.mic_btn.setText("Mic Unavailable (Use Text)")
        elif available and not self._recording:
            self.mic_btn.setText("☾  Click to Speak")
