"""Main floating Moonlit Luxury companion window for RŪVI."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPointF, QSize, Qt, Signal
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QColor,
    QIcon,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QPushButton,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from ruvi.services.event_bus import CompanionState, EventBus
from ruvi.settings import SettingsManager
from ruvi.ui.companion import LunarRabbitWidget
from ruvi.ui.controls import ConfirmBanner, ControlsBar
from ruvi.ui.theme import (
    ELECTRIC_LILAC,
    LUNAR_SILVER,
    MIDNIGHT_PLUM,
    MOON_LAVENDER,
    OBSIDIAN,
    SECONDARY_TEXT,
    SOFT_ROSE,
    WARM_PEARL,
    build_stylesheet,
    display_font,
    mono_font,
)
from ruvi.ui.transcript import TranscriptWidget


def _create_tray_icon() -> QIcon:
    """Create a crisp moonlit-lavender crescent tray icon."""
    pm = QPixmap(64, 64)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(OBSIDIAN))
    p.drawEllipse(4, 4, 56, 56)

    crescent = QPainterPath()
    crescent.addEllipse(QPointF(32, 32), 20, 20)
    cutout = QPainterPath()
    cutout.addEllipse(QPointF(40, 28), 17, 17)
    crescent = crescent.subtracted(cutout)
    p.setBrush(QColor(MOON_LAVENDER))
    p.drawPath(crescent)
    p.end()
    return QIcon(pm)


class MainWindow(QMainWindow):
    """Floating desktop companion window with Expanded and Compact modes."""

    settings_requested = Signal()
    clear_requested = Signal()
    confirm_action = Signal(str)
    cancel_action = Signal(str)
    quit_requested = Signal()

    def __init__(self, bus: EventBus, settings_mgr: SettingsManager) -> None:
        super().__init__()
        self._bus = bus
        self._settings_mgr = settings_mgr
        self._force_quit = False
        self._compact_mode = False
        self._expanded_size = QSize(settings_mgr.settings.window_width, settings_mgr.settings.window_height)

        s = settings_mgr.settings
        self.setWindowTitle("RŪVI")
        self.resize(self._expanded_size)
        self.setMinimumSize(320, 340)
        self.setStyleSheet(build_stylesheet(s.accent))

        root = QWidget()
        root.setObjectName("RootContainer")
        self.setCentralWidget(root)

        main_layout = QVBoxLayout(root)
        main_layout.setContentsMargins(18, 16, 18, 16)
        main_layout.setSpacing(12)

        # --- Minimal Luxury Header ---
        header = QHBoxLayout()
        header.setSpacing(7)

        self._activity_dot = QLabel("✦")
        self._activity_dot.setStyleSheet(f"color: {MOON_LAVENDER}; font-size: 11px;")

        self._wordmark = QLabel("RŪVI")
        self._wordmark.setObjectName("Wordmark")
        self._wordmark.setFont(display_font(17))

        self._state_pill = QLabel("IDLE")
        self._state_pill.setObjectName("StatePill")
        self._state_pill.setFont(mono_font(8))

        self._mode_btn = QPushButton(s.intelligence_mode.upper())
        self._mode_btn.setObjectName("HeaderGhostBtn")
        self._mode_btn.setFixedHeight(25)
        self._mode_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._mode_btn.setToolTip("Intelligence Mode: LOCAL / AUTO / ADVANCED (click to cycle)")
        self._mode_btn.clicked.connect(self._cycle_mode)
        self._update_ai_indicator()

        self._compact_btn = QPushButton("Compact")
        self._compact_btn.setObjectName("HeaderGhostBtn")
        self._compact_btn.setFixedHeight(25)
        self._compact_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._compact_btn.setToolTip("Switch between Compact and Expanded companion mode (Ctrl+M)")
        self._compact_btn.clicked.connect(self.toggle_compact_mode)

        self._mute_btn = QPushButton("Voice")
        self._mute_btn.setObjectName("HeaderGhostBtn")
        self._mute_btn.setFixedHeight(25)
        self._mute_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._mute_btn.setToolTip("Toggle spoken responses")
        self._update_mute_button(s.voice_enabled)

        self._settings_btn = QPushButton("Settings")
        self._settings_btn.setObjectName("HeaderGhostBtn")
        self._settings_btn.setFixedHeight(25)
        self._settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._settings_btn.clicked.connect(self.settings_requested.emit)

        header.addWidget(self._activity_dot)
        header.addWidget(self._wordmark)
        header.addStretch(1)
        header.addWidget(self._state_pill)
        header.addWidget(self._mode_btn)
        header.addWidget(self._compact_btn)
        header.addWidget(self._mute_btn)
        header.addWidget(self._settings_btn)

        # --- Centerpiece: Signature Lunar Rabbit Avatar ---
        self.avatar = LunarRabbitWidget()
        self.avatar.set_appearance(s.accent, s.animation_intensity, s.reduced_motion)

        # --- Editorial Transcript ---
        self.transcript = TranscriptWidget()
        self.transcript.setMinimumHeight(140)

        # --- Confirmation banner ---
        self.confirm_banner = ConfirmBanner()
        self.confirm_banner.confirmed.connect(self.confirm_action.emit)
        self.confirm_banner.cancelled.connect(self.cancel_action.emit)

        # --- Controls ---
        self.controls = ControlsBar()

        main_layout.addLayout(header)
        main_layout.addWidget(self.avatar, 5)
        main_layout.addWidget(self.transcript, 4)
        main_layout.addWidget(self.confirm_banner)
        main_layout.addWidget(self.controls)

        # --- Signals ---
        self._bus.state_changed.connect(self._on_state_changed)
        self._bus.mic_energy.connect(self.avatar.set_energy)
        self._bus.tts_energy.connect(self.avatar.set_energy)
        self._bus.transcript_message.connect(self.transcript.add_message)
        self._bus.confirmation_requested.connect(self.confirm_banner.show_request)
        self._bus.confirmation_cleared.connect(self.confirm_banner.clear_request)

        # --- Shortcuts ---
        QShortcut(QKeySequence("Escape"), self, activated=self.controls.stop_requested.emit)
        QShortcut(QKeySequence("Ctrl+Space"), self, activated=self.controls.mic_toggled.emit)
        QShortcut(QKeySequence("Ctrl+,"), self, activated=self.settings_requested.emit)
        QShortcut(QKeySequence("Ctrl+M"), self, activated=self.toggle_compact_mode)

        # --- System Tray (when supported) ---
        self._tray: QSystemTrayIcon | None = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self._setup_tray()

    @property
    def mute_button(self) -> QPushButton:
        return self._mute_btn

    @property
    def is_compact(self) -> bool:
        return self._compact_mode

    def toggle_compact_mode(self) -> None:
        """Smoothly switch between Compact and Expanded companion layouts."""
        if not self._compact_mode:
            self._expanded_size = self.size()
            self._compact_mode = True
            self.transcript.hide()
            self.controls.set_compact(True)
            self._mute_btn.hide()
            self._compact_btn.setText("Expand")
            self.resize(340, 360)
        else:
            self._compact_mode = False
            self.transcript.show()
            self.controls.set_compact(False)
            self._mute_btn.show()
            self._compact_btn.setText("Compact")
            self.resize(self._expanded_size)

    def update_voice_toggle(self, enabled: bool) -> None:
        self._update_mute_button(enabled)

    def _update_mute_button(self, enabled: bool) -> None:
        self._mute_btn.setText("Voice On" if enabled else "Muted")
        col = WARM_PEARL if enabled else SECONDARY_TEXT
        self._mute_btn.setStyleSheet(
            f"QPushButton#HeaderGhostBtn {{ color: {col}; }}"
        )

    def _cycle_mode(self) -> None:
        order = ("local", "auto", "advanced")
        cur = self._settings_mgr.settings.intelligence_mode
        nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else "local"
        self._settings_mgr.settings.intelligence_mode = nxt
        self._settings_mgr.save()
        self._mode_btn.setText(nxt.upper())
        self._update_ai_indicator()

    def _update_ai_indicator(self) -> None:
        s = self._settings_mgr.settings
        mode = s.intelligence_mode.upper()
        self._mode_btn.setText(mode)
        if mode == "LOCAL":
            tip = f"Mode: LOCAL · Ollama ({s.ollama_model})" if s.ollama_enabled else "Mode: LOCAL · Deterministic only"
        elif mode == "ADVANCED":
            tip = f"Mode: ADVANCED · {s.remote_model or 'unconfigured'}" if s.remote_enabled else "Mode: ADVANCED · Remote unconfigured"
        else:
            tip = f"Mode: AUTO · Local ({s.ollama_model}) + optional escalation"
        self._activity_dot.setToolTip(tip)

    def apply_settings(self) -> None:
        """Refresh theme, AI indicator, and avatar appearance after settings change."""
        s = self._settings_mgr.settings
        self.setStyleSheet(build_stylesheet(s.accent))
        self.avatar.set_appearance(s.accent, s.animation_intensity, s.reduced_motion)
        self._update_mute_button(s.voice_enabled)
        self._update_ai_indicator()

    def _setup_tray(self) -> None:
        tray = QSystemTrayIcon(_create_tray_icon(), self)
        tray.setToolTip("RŪVI — Moonlit Companion")
        menu = QMenu()
        show_act = QAction("Show / Hide RŪVI", self)
        show_act.triggered.connect(self.toggle_visibility)
        quit_act = QAction("Quit RŪVI", self)
        quit_act.triggered.connect(self.force_quit)
        menu.addAction(show_act)
        menu.addSeparator()
        menu.addAction(quit_act)
        tray.setContextMenu(menu)
        tray.activated.connect(self._on_tray_activated)
        tray.show()
        self._tray = tray

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.toggle_visibility()

    def toggle_visibility(self) -> None:
        """Show and raise, or hide to tray."""
        if self.isVisible() and not self.isMinimized():
            self.hide()
        else:
            self.showNormal()
            self.raise_()
            self.activateWindow()

    def force_quit(self) -> None:
        """Quit application cleanly even when tray is active."""
        self._force_quit = True
        self.quit_requested.emit()
        self.close()

    def _on_state_changed(self, state_val: str, status_label: str) -> None:
        try:
            state = CompanionState(state_val)
        except ValueError:
            state = CompanionState.IDLE
        self.avatar.set_state(state)
        self._state_pill.setText(status_label.upper())

        dot_color = MOON_LAVENDER
        if state == CompanionState.ERROR:
            dot_color = SOFT_ROSE
        elif state in (CompanionState.THINKING, CompanionState.TRANSCRIBING):
            dot_color = ELECTRIC_LILAC
        elif state == CompanionState.SUCCESS:
            dot_color = WARM_PEARL
        elif state in (CompanionState.PAUSED, CompanionState.CANCELLING):
            dot_color = SECONDARY_TEXT
        self._activity_dot.setStyleSheet(f"color: {dot_color}; font-size: 11px;")

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802
        if event.type() == QEvent.Type.WindowStateChange:
            self.avatar.set_active(not self.isMinimized())
        super().changeEvent(event)

    def hideEvent(self, event) -> None:  # noqa: N802
        self.avatar.set_active(False)
        super().hideEvent(event)

    def showEvent(self, event) -> None:  # noqa: N802
        self.avatar.set_active(True)
        super().showEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        if not self._compact_mode:
            self._settings_mgr.settings.window_width = self.width()
            self._settings_mgr.settings.window_height = self.height()
            self._settings_mgr.save()

        if self._tray is not None and not self._force_quit:
            self.hide()
            event.ignore()
            return
        self.quit_requested.emit()
        event.accept()
