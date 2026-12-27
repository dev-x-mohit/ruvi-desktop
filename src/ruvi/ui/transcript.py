"""Editorial conversation view with restrained Moonlit Luxury typography."""

from __future__ import annotations

from datetime import datetime
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ruvi.ui.theme import (
    LUNAR_SILVER,
    MOON_LAVENDER,
    SECONDARY_TEXT,
    SOFT_ROSE,
    WARM_PEARL,
    mono_font,
    ui_font,
)


class TranscriptWidget(QScrollArea):
    """Scrollable editorial transcript with subtle hairline separation."""

    MAX_MESSAGES = 80

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("TranscriptArea")
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._viewport = QWidget()
        self._viewport.setObjectName("TranscriptViewport")
        self._layout = QVBoxLayout(self._viewport)
        self._layout.setContentsMargins(14, 12, 14, 12)
        self._layout.setSpacing(12)
        self._layout.addStretch(1)
        self.setWidget(self._viewport)

        self._empty_label = QLabel(
            "A quiet lunar sanctuary.\n"
            "Speak naturally or type below — try \"What time is it?\" or \"Battery status\"."
        )
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_label.setWordWrap(True)
        self._empty_label.setFont(ui_font(10))
        self._empty_label.setStyleSheet(
            f"color: {SECONDARY_TEXT}; font-size: 11.5px; line-height: 1.5; padding: 18px 10px;"
        )
        self._layout.insertWidget(0, self._empty_label)
        self._message_widgets: list[QWidget] = []

    def add_message(self, role: str, text: str) -> None:
        """Append an editorial message entry to the transcript."""
        if not text.strip():
            return
        self._empty_label.hide()

        entry = QFrame()
        entry.setObjectName("ChatEntry")
        entry_layout = QVBoxLayout(entry)
        entry_layout.setContentsMargins(10, 4, 8, 6)
        entry_layout.setSpacing(3)

        stamp = datetime.now().strftime("%H:%M")
        meta_row = QHBoxLayout()
        meta_row.setContentsMargins(0, 0, 0, 0)
        meta_lbl = QLabel()
        meta_lbl.setFont(mono_font(8))

        body_lbl = QLabel(text)
        body_lbl.setWordWrap(True)
        body_lbl.setFont(ui_font(10))
        body_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        if role == "user":
            meta_lbl.setText(f"YOU  ·  {stamp}")
            meta_lbl.setStyleSheet(
                f"color: {SECONDARY_TEXT}; font-size: 9.5px; letter-spacing: 1.6px;"
            )
            meta_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)
            body_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)
            body_lbl.setStyleSheet(f"color: {LUNAR_SILVER}; font-size: 12.5px;")
            entry.setStyleSheet(
                "QFrame#ChatEntry { background-color: rgba(56, 35, 74, 58); "
                "border-right: 2px solid rgba(240, 182, 207, 110); "
                "border-radius: 8px; } "
                "QLabel { border: none; background: transparent; }"
            )
        elif role == "assistant":
            meta_lbl.setText(f"RŪVI  ·  {stamp}")
            meta_lbl.setStyleSheet(
                f"color: {MOON_LAVENDER}; font-size: 9.5px; font-weight: 600; letter-spacing: 1.8px;"
            )
            body_lbl.setStyleSheet(f"color: {WARM_PEARL}; font-size: 12.5px;")
            entry.setStyleSheet(
                "QFrame#ChatEntry { background: transparent; "
                "border-left: 2px solid rgba(184, 163, 255, 130); "
                "border-radius: 0px; } "
                "QLabel { border: none; background: transparent; }"
            )
        elif role == "error":
            meta_lbl.setText(f"NOTICE  ·  {stamp}")
            meta_lbl.setStyleSheet(
                f"color: {SOFT_ROSE}; font-size: 9.5px; font-weight: 600; letter-spacing: 1.6px;"
            )
            body_lbl.setStyleSheet(f"color: {SOFT_ROSE}; font-size: 12px;")
            entry.setStyleSheet(
                "QFrame#ChatEntry { background-color: rgba(56, 35, 74, 48); "
                "border-left: 2px solid rgba(240, 182, 207, 140); "
                "border-radius: 4px; } "
                "QLabel { border: none; background: transparent; }"
            )
        else:
            meta_lbl.setText(f"SYSTEM  ·  {stamp}")
            meta_lbl.setStyleSheet(f"color: {SECONDARY_TEXT}; font-size: 9px; letter-spacing: 1.5px;")
            body_lbl.setFont(mono_font(8))
            body_lbl.setStyleSheet(f"color: {SECONDARY_TEXT}; font-size: 10.5px;")
            entry.setStyleSheet(
                "QFrame#ChatEntry { background: transparent; border: none; } "
                "QLabel { border: none; background: transparent; }"
            )

        meta_row.addWidget(meta_lbl)
        entry_layout.addLayout(meta_row)
        entry_layout.addWidget(body_lbl)

        insert_idx = max(0, self._layout.count() - 1)
        self._layout.insertWidget(insert_idx, entry)
        self._message_widgets.append(entry)

        while len(self._message_widgets) > self.MAX_MESSAGES:
            oldest = self._message_widgets.pop(0)
            self._layout.removeWidget(oldest)
            oldest.deleteLater()

        QTimer.singleShot(15, self._scroll_to_bottom)

    def clear(self) -> None:
        """Remove all messages from the transcript."""
        for widget in self._message_widgets:
            self._layout.removeWidget(widget)
            widget.deleteLater()
        self._message_widgets.clear()
        self._empty_label.show()

    def _scroll_to_bottom(self) -> None:
        bar = self.verticalScrollBar()
        bar.setValue(bar.maximum())
