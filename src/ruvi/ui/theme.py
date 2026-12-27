"""Moonlit Luxury design tokens, typography, and QSS stylesheet for RŪVI V2."""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QFontDatabase

# V2 Moonlit Luxury Palette
OBSIDIAN = "#090A12"
MIDNIGHT_PLUM = "#17101F"
DEEP_VIOLET = "#38234A"
MOON_LAVENDER = "#B8A3FF"
ELECTRIC_LILAC = "#D3BFFF"
LUNAR_SILVER = "#EAE8F5"
SOFT_ROSE = "#F0B6CF"
WARM_PEARL = "#FFF0E7"
MUTED_BLUE = "#8BBEFF"
SECONDARY_TEXT = "#9D99AF"

# Compatibility aliases for existing imports
BG_VOID = OBSIDIAN
DEEP_INDIGO = MIDNIGHT_PLUM
MOON_SILVER = LUNAR_SILVER
SOFT_LAVENDER = MOON_LAVENDER
ELECTRIC_CYAN = ELECTRIC_LILAC
MUTED_BLUE_GRAY = SECONDARY_TEXT
ALERT_CORAL = SOFT_ROSE

ACCENT_MAP = {
    "lavender": MOON_LAVENDER,
    "lilac": ELECTRIC_LILAC,
    "rose": SOFT_ROSE,
    "silver": LUNAR_SILVER,
    "cyan": MOON_LAVENDER,  # Map legacy V1 default gracefully to Moon Lavender
}


def accent_hex(accent_name: str) -> str:
    """Return hex color for the selected Moonlit Luxury accent token."""
    return ACCENT_MAP.get(accent_name, MOON_LAVENDER)


def accent_qcolor(accent_name: str) -> QColor:
    """Return QColor for the selected accent token."""
    return QColor(accent_hex(accent_name))


def display_font(size: int = 17, weight: QFont.Weight = QFont.Weight.Light) -> QFont:
    """Editorial serif for the RŪVI luxury wordmark."""
    families = set(QFontDatabase.families())
    for cand in ("Cormorant Garamond", "Playfair Display", "DejaVu Serif", "Serif"):
        if cand in families:
            family = cand
            break
    else:
        family = "Serif"
    font = QFont(family, size)
    font.setWeight(weight)
    font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 5.5)
    return font


def ui_font(size: int = 10, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    """Clean geometric sans-serif for interface and editorial chat."""
    families = set(QFontDatabase.families())
    for cand in ("Manrope", "Inter", "Fira Sans", "DejaVu Sans", "Sans Serif"):
        if cand in families:
            family = cand
            break
    else:
        family = "Sans Serif"
    font = QFont(family, size)
    font.setWeight(weight)
    return font


def mono_font(size: int = 8) -> QFont:
    """Restrained monospace for metadata and status labels."""
    families = set(QFontDatabase.families())
    for cand in ("JetBrains Mono", "Fira Mono", "DejaVu Sans Mono", "Monospace"):
        if cand in families:
            family = cand
            break
    else:
        family = "Monospace"
    return QFont(family, size)


def build_stylesheet(accent_name: str = "lavender") -> str:
    """Generate the Moonlit Luxury QSS stylesheet."""
    accent = accent_hex(accent_name)
    return f"""
    QMainWindow, QDialog {{
        background-color: {OBSIDIAN};
        color: {LUNAR_SILVER};
        font-family: "Fira Sans", "DejaVu Sans", sans-serif;
    }}
    QWidget#RootContainer {{
        background-color: qradialgradient(
            cx: 0.5, cy: 0.24, radius: 0.92,
            fx: 0.5, fy: 0.18,
            stop: 0 rgba(56, 35, 74, 115),
            stop: 0.42 {MIDNIGHT_PLUM},
            stop: 1 {OBSIDIAN}
        );
        border: 1px solid rgba(234, 232, 245, 28);
        border-radius: 22px;
    }}
    QLabel#Wordmark {{
        color: {WARM_PEARL};
        letter-spacing: 5px;
    }}
    QLabel#StatePill {{
        color: {accent};
        background-color: rgba(23, 16, 31, 175);
        border: 1px solid rgba(184, 163, 255, 55);
        border-radius: 9px;
        padding: 2px 10px;
        font-size: 10px;
        letter-spacing: 1.5px;
    }}
    QLabel#MutedMeta {{
        color: {SECONDARY_TEXT};
        font-size: 10.5px;
    }}
    QScrollArea#TranscriptArea {{
        background-color: rgba(9, 10, 18, 120);
        border: 1px solid rgba(234, 232, 245, 16);
        border-radius: 14px;
    }}
    QWidget#TranscriptViewport {{
        background: transparent;
    }}
    QLineEdit#CommandInput {{
        background-color: rgba(23, 16, 31, 180);
        color: {WARM_PEARL};
        border: 1px solid rgba(234, 232, 245, 24);
        border-radius: 12px;
        padding: 9px 14px;
        font-size: 12.5px;
        selection-background-color: {DEEP_VIOLET};
        selection-color: {WARM_PEARL};
    }}
    QLineEdit#CommandInput:focus {{
        border: 1px solid rgba(184, 163, 255, 140);
        background-color: rgba(31, 21, 43, 220);
    }}
    QPushButton {{
        background-color: rgba(23, 16, 31, 165);
        color: {LUNAR_SILVER};
        border: 1px solid rgba(234, 232, 245, 24);
        border-radius: 10px;
        padding: 6px 12px;
        font-size: 11.5px;
    }}
    QPushButton:hover {{
        border: 1px solid rgba(211, 191, 255, 120);
        background-color: rgba(56, 35, 74, 145);
        color: {WARM_PEARL};
    }}
    QPushButton:pressed {{
        background-color: rgba(17, 12, 24, 230);
    }}
    QPushButton:disabled {{
        color: rgba(157, 153, 175, 95);
        border: 1px solid rgba(234, 232, 245, 10);
    }}
    QPushButton#HeaderGhostBtn {{
        background-color: transparent;
        color: {SECONDARY_TEXT};
        border: 1px solid rgba(234, 232, 245, 16);
        border-radius: 9px;
        padding: 3px 9px;
        font-size: 10.5px;
    }}
    QPushButton#HeaderGhostBtn:hover {{
        color: {WARM_PEARL};
        border: 1px solid rgba(184, 163, 255, 95);
        background-color: rgba(56, 35, 74, 90);
    }}
    QPushButton#MicButton {{
        background-color: qlineargradient(
            x1: 0, y1: 0, x2: 1, y2: 1,
            stop: 0 rgba(56, 35, 74, 200),
            stop: 1 rgba(23, 16, 31, 225)
        );
        border: 1px solid rgba(184, 163, 255, 105);
        border-radius: 20px;
        padding: 9px 18px;
        font-weight: 500;
        letter-spacing: 0.8px;
        color: {WARM_PEARL};
    }}
    QPushButton#MicButton:hover {{
        border: 1px solid {ELECTRIC_LILAC};
        background-color: qlineargradient(
            x1: 0, y1: 0, x2: 1, y2: 1,
            stop: 0 rgba(78, 48, 104, 225),
            stop: 1 rgba(34, 22, 48, 235)
        );
    }}
    QPushButton#MicButton[recording="true"] {{
        background-color: rgba(184, 163, 255, 34);
        border: 1.5px solid {ELECTRIC_LILAC};
        color: {WARM_PEARL};
    }}
    QPushButton#StopButton {{
        background-color: rgba(240, 182, 207, 16);
        border: 1px solid rgba(240, 182, 207, 65);
        color: {SOFT_ROSE};
        border-radius: 20px;
        padding: 9px 15px;
    }}
    QPushButton#StopButton:hover {{
        background-color: rgba(240, 182, 207, 36);
        border: 1px solid {SOFT_ROSE};
    }}
    QFrame#ConfirmBanner {{
        background-color: rgba(23, 16, 31, 235);
        border: 1px solid rgba(184, 163, 255, 120);
        border-radius: 14px;
    }}
    QTabWidget::pane {{
        border: 1px solid rgba(234, 232, 245, 22);
        border-radius: 12px;
        background-color: rgba(17, 12, 24, 210);
        padding: 6px;
    }}
    QTabBar::tab {{
        background: transparent;
        color: {SECONDARY_TEXT};
        padding: 6px 12px;
        border-bottom: 2px solid transparent;
    }}
    QTabBar::tab:selected {{
        color: {WARM_PEARL};
        border-bottom: 2px solid {accent};
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 5px;
        margin: 6px 2px;
    }}
    QScrollBar::handle:vertical {{
        background: rgba(184, 163, 255, 65);
        border-radius: 2.5px;
        min-height: 24px;
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
    }}
    """
