"""Signature Lunar Rabbit companion avatar rendered procedurally with QPainter."""

from __future__ import annotations

import math
import time
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

from ruvi.services.event_bus import CompanionState
from ruvi.ui.theme import (
    DEEP_VIOLET,
    ELECTRIC_LILAC,
    LUNAR_SILVER,
    MIDNIGHT_PLUM,
    MOON_LAVENDER,
    OBSIDIAN,
    SECONDARY_TEXT,
    SOFT_ROSE,
    WARM_PEARL,
    accent_qcolor,
)


class LunarRabbitWidget(QWidget):
    """Bespoke Moonlit Luxury Lunar Rabbit companion centerpiece."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(190, 180)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self._state = CompanionState.IDLE
        self._accent_name = "lavender"
        self._animation_intensity = 1.0
        self._reduced_motion = False

        self._target_energy = 0.0
        self._smooth_energy = 0.0
        self._phase = 0.0
        self._orbit_angle = 0.0
        self._crescent_angle = 0.0
        self._ear_tilt = 0.0
        self._ear_target_tilt = 0.0
        self._head_bob = 0.0
        self._sweep_progress = -1.0
        self._last_tick = time.monotonic()

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._on_tick)
        self._timer.start()

    def set_state(self, state: CompanionState) -> None:
        """Transition avatar to a new CompanionState."""
        if state == self._state:
            return
        self._state = state
        if state == CompanionState.SUCCESS:
            self._sweep_progress = 0.0
        if state == CompanionState.PAUSED:
            self._target_energy = 0.0
        self.update()

    def set_energy(self, level: float) -> None:
        """Update real-time audio energy (0.0 .. 1.0) from mic or TTS."""
        self._target_energy = max(0.0, min(1.0, float(level)))

    def set_appearance(
        self,
        accent_name: str,
        animation_intensity: float,
        reduced_motion: bool,
    ) -> None:
        """Apply appearance settings to the avatar."""
        self._accent_name = accent_name
        self._animation_intensity = max(0.0, min(1.0, animation_intensity))
        self._reduced_motion = reduced_motion
        self._timer.setInterval(50 if reduced_motion else 33)
        self.update()

    def set_active(self, active: bool) -> None:
        """Pause rendering ticks when window is hidden or minimized."""
        if active and not self._timer.isActive():
            self._last_tick = time.monotonic()
            self._timer.start()
        elif not active and self._timer.isActive():
            self._timer.stop()

    def _on_tick(self) -> None:
        now = time.monotonic()
        dt = min(0.1, max(0.005, now - self._last_tick))
        self._last_tick = now

        motion = 0.5 if self._reduced_motion else self._animation_intensity

        if self._target_energy > self._smooth_energy:
            self._smooth_energy += (self._target_energy - self._smooth_energy) * 0.45
        else:
            self._smooth_energy += (self._target_energy - self._smooth_energy) * 0.16

        if self._state == CompanionState.PAUSED:
            self._phase += dt * 0.45 * motion
            self._orbit_angle += dt * 0.12 * motion
            self._ear_target_tilt = -0.18
        elif self._state == CompanionState.LISTENING:
            self._phase += dt * 2.1 * motion
            self._orbit_angle += dt * 0.85 * motion
            self._ear_target_tilt = 0.16 + self._smooth_energy * 0.14
        elif self._state == CompanionState.TRANSCRIBING:
            self._phase += dt * 1.9 * motion
            self._orbit_angle += dt * 1.4 * motion
            self._crescent_angle += dt * 0.8 * motion
            self._ear_target_tilt = 0.10
        elif self._state == CompanionState.THINKING:
            self._phase += dt * 2.4 * motion
            self._orbit_angle += dt * 1.9 * motion
            self._crescent_angle += dt * 1.2 * motion
            self._ear_target_tilt = 0.08
        elif self._state == CompanionState.CANCELLING:
            self._phase += dt * 1.2 * motion
            self._orbit_angle += dt * 0.3 * motion
            self._ear_target_tilt = -0.08
        elif self._state == CompanionState.SPEAKING:
            self._phase += dt * 2.6 * motion
            self._orbit_angle += dt * 0.95 * motion
            self._ear_target_tilt = 0.06 + self._smooth_energy * 0.10
        elif self._state == CompanionState.SUCCESS:
            self._phase += dt * 1.8 * motion
            self._orbit_angle += dt * 1.2 * motion
            self._ear_target_tilt = 0.18
            if self._sweep_progress >= 0.0:
                self._sweep_progress += dt * 1.45
                if self._sweep_progress > 1.25:
                    self._sweep_progress = -1.0
        elif self._state == CompanionState.ERROR:
            self._phase += dt * 1.1 * motion
            self._orbit_angle += dt * 0.25 * motion
            self._ear_target_tilt = -0.12
        else:  # IDLE
            self._phase += dt * 1.05 * motion
            self._orbit_angle += dt * 0.38 * motion
            self._ear_target_tilt = 0.0

        self._ear_tilt += (self._ear_target_tilt - self._ear_tilt) * min(1.0, dt * 7.5)
        self._head_bob = math.sin(self._phase) * (3.8 if self._state != CompanionState.PAUSED else 0.8) * motion
        self.update()

    def _state_colors(self) -> tuple[QColor, QColor]:
        """Return (primary_glow, secondary_accent) for current state."""
        accent = accent_qcolor(self._accent_name)
        if self._state == CompanionState.ERROR:
            return QColor(SOFT_ROSE), QColor(DEEP_VIOLET)
        if self._state == CompanionState.PAUSED:
            return QColor(SECONDARY_TEXT), QColor(MIDNIGHT_PLUM)
        if self._state == CompanionState.THINKING:
            return QColor(ELECTRIC_LILAC), QColor(MOON_LAVENDER)
        if self._state == CompanionState.TRANSCRIBING:
            return QColor(MOON_LAVENDER), QColor(LUNAR_SILVER)
        if self._state == CompanionState.CANCELLING:
            return QColor(SECONDARY_TEXT), QColor(SOFT_ROSE)
        if self._state == CompanionState.SUCCESS:
            return QColor(WARM_PEARL), QColor(SOFT_ROSE)
        return accent, QColor(SOFT_ROSE)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w = self.width()
        h = self.height()
        cx = w / 2.0
        cy = h * 0.61 + self._head_bob
        scale = min(w / 250.0, h / 235.0)
        scale = max(0.52, min(1.5, scale))

        primary, secondary = self._state_colors()
        dim_factor = 0.40 if self._state == CompanionState.PAUSED else 1.0
        if self._state == CompanionState.ERROR:
            dim_factor = 0.72 + 0.16 * math.sin(self._phase * 2.0)

        # 1. Soft moonlit atmospheric halo
        bloom_r = 112.0 * scale * (1.0 + self._smooth_energy * 0.15)
        bloom = QRadialGradient(cx, cy - 12 * scale, bloom_r)
        c_in = QColor(primary)
        c_in.setAlpha(int(48 * dim_factor))
        c_mid = QColor(DEEP_VIOLET)
        c_mid.setAlpha(int(42 * dim_factor))
        c_out = QColor(OBSIDIAN)
        c_out.setAlpha(0)
        bloom.setColorAt(0.0, c_in)
        bloom.setColorAt(0.52, c_mid)
        bloom.setColorAt(1.0, c_out)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(bloom)
        painter.drawEllipse(QPointF(cx, cy - 12 * scale), bloom_r, bloom_r)

        # 2. Delicate celestial crescent moon & orbital ring
        self._draw_celestial_backdrop(painter, cx, cy - 8 * scale, scale, primary, secondary, dim_factor)

        # 3. Listening / Speaking expanding moonlit audio ring
        if self._state in (CompanionState.LISTENING, CompanionState.SPEAKING):
            self._draw_audio_halo(painter, cx, cy, scale, primary)

        # 4. Sculpted Lunar Rabbit (with subtle 2.5° poise)
        painter.save()
        painter.translate(cx, cy)
        painter.rotate(-2.2 + math.sin(self._phase * 0.7) * 0.9)
        self._draw_ears(painter, scale, primary, secondary, dim_factor)
        self._draw_head(painter, scale, primary, secondary, dim_factor)
        painter.restore()

        # 5. Success lunar shimmer sweep
        if self._sweep_progress >= 0.0:
            sweep_y = (cy - 102 * scale) + self._sweep_progress * (170 * scale)
            shimmer = QLinearGradient(cx - 56 * scale, sweep_y, cx + 56 * scale, sweep_y)
            shimmer.setColorAt(0.0, QColor(255, 240, 231, 0))
            shimmer.setColorAt(0.5, QColor(255, 240, 231, 180))
            shimmer.setColorAt(1.0, QColor(255, 240, 231, 0))
            painter.setPen(QPen(shimmer, 2.2 * scale))
            painter.drawLine(QPointF(cx - 56 * scale, sweep_y), QPointF(cx + 56 * scale, sweep_y))

    def _draw_celestial_backdrop(
        self,
        painter: QPainter,
        cx: float,
        cy: float,
        scale: float,
        primary: QColor,
        secondary: QColor,
        dim_factor: float,
    ) -> None:
        painter.save()
        painter.translate(cx, cy)

        # Single delicate elliptical orbit
        painter.save()
        painter.rotate(-15 + math.sin(self._orbit_angle * 0.35) * 3.0)
        ring_col = QColor(LUNAR_SILVER)
        ring_col.setAlpha(int(36 * dim_factor))
        painter.setPen(QPen(ring_col, 0.9 * scale))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QRectF(-80 * scale, -27 * scale, 160 * scale, 54 * scale))
        painter.restore()

        # Waxing crescent moon accent (orbits gently when THINKING)
        painter.save()
        if self._state == CompanionState.THINKING:
            ang = self._crescent_angle
            moon_x = math.cos(ang) * 68 * scale
            moon_y = math.sin(ang) * 34 * scale - 14 * scale
            painter.translate(moon_x, moon_y)
            painter.rotate(math.degrees(ang) * 0.3)
            m_rad = 11.0 * scale
        else:
            painter.translate(-56 * scale, -34 * scale)
            painter.rotate(-18)
            m_rad = 14.0 * scale

        crescent = QPainterPath()
        crescent.addEllipse(QPointF(0, 0), m_rad, m_rad)
        cutout = QPainterPath()
        cutout.addEllipse(QPointF(m_rad * 0.42, -m_rad * 0.14), m_rad * 0.88, m_rad * 0.88)
        crescent = crescent.subtracted(cutout)

        m_col = QColor(WARM_PEARL if self._state != CompanionState.ERROR else SOFT_ROSE)
        m_col.setAlpha(int(165 * dim_factor))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(m_col)
        painter.drawPath(crescent)
        painter.restore()

        # Restrained orbital lunar motes
        mote_count = 3 if self._reduced_motion else 5
        converge = 0.76 if self._state == CompanionState.THINKING else 1.0
        for i in range(mote_count):
            ang = self._orbit_angle + i * (2 * math.pi / mote_count)
            px = math.cos(ang) * 76 * scale * converge
            py = math.sin(ang) * 28 * scale * converge
            mote_col = QColor(WARM_PEARL if i % 2 == 0 else primary)
            mote_col.setAlpha(int((115 + 55 * math.sin(self._phase + i)) * dim_factor))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(mote_col)
            r_dot = (1.8 if i % 2 == 0 else 1.2) * scale
            painter.drawEllipse(QPointF(px, py), r_dot, r_dot)

        painter.restore()

    def _draw_audio_halo(
        self,
        painter: QPainter,
        cx: float,
        cy: float,
        scale: float,
        primary: QColor,
    ) -> None:
        base_r = 49 * scale
        amp = (3.0 + self._smooth_energy * 9.5) * scale
        points: list[QPointF] = []
        steps = 72
        for i in range(steps + 1):
            theta = (i / steps) * 2 * math.pi
            ripple = 0.55 * math.sin(theta * 3 + self._phase * 2.0) + 0.45 * math.cos(theta * 2 - self._phase * 1.4)
            r = base_r + ripple * amp
            points.append(QPointF(cx + math.cos(theta) * r, cy + math.sin(theta) * r))

        path = QPainterPath(points[0])
        for pt in points[1:]:
            path.lineTo(pt)

        col = QColor(primary)
        col.setAlpha(int(105 + self._smooth_energy * 135))
        painter.setPen(QPen(col, 1.4 * scale))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)

    def _draw_ears(
        self,
        painter: QPainter,
        scale: float,
        primary: QColor,
        secondary: QColor,
        dim_factor: float,
    ) -> None:
        # Subtle asymmetry: left ear slightly taller & poised, right ear gently relaxed
        ear_specs = [
            (-1, -13.5, 84.0, 1.0),
            (1, 16.5, 79.0, -0.8),
        ]
        for side, base_deg, length, asym in ear_specs:
            painter.save()
            pivot_x = side * 14.5 * scale
            pivot_y = -24 * scale
            painter.translate(pivot_x, pivot_y)

            sway = math.sin(self._phase * 0.9 + side) * 1.4 + asym
            dynamic_deg = -side * (self._ear_tilt * 24.0) + sway
            painter.rotate(base_deg + dynamic_deg)

            ear = QPainterPath()
            ear.moveTo(0, 0)
            ear.cubicTo(
                side * 11 * scale, -22 * scale,
                side * 10 * scale, -length * 0.78 * scale,
                side * 1.5 * scale, -length * scale,
            )
            ear.cubicTo(
                -side * 7.5 * scale, -length * 0.74 * scale,
                -side * 9 * scale, -24 * scale,
                0, 0,
            )

            grad = QLinearGradient(0, -length * scale, 0, 0)
            grad.setColorAt(0.0, QColor(234, 232, 245, int(215 * dim_factor)))
            grad.setColorAt(0.35, QColor(56, 35, 74, int(235 * dim_factor)))
            grad.setColorAt(1.0, QColor(23, 16, 31, int(245 * dim_factor)))

            rim = QColor(LUNAR_SILVER)
            rim.setAlpha(int(170 * dim_factor))
            painter.setPen(QPen(rim, 1.15 * scale))
            painter.setBrush(grad)
            painter.drawPath(ear)

            # Delicate rose-lavender inner ear glow
            inner_grad = QLinearGradient(0, -length * 0.75 * scale, 0, -10 * scale)
            c_top = QColor(secondary)
            c_top.setAlpha(int((110 + self._smooth_energy * 85) * dim_factor))
            c_bot = QColor(primary)
            c_bot.setAlpha(int(45 * dim_factor))
            inner_grad.setColorAt(0.0, c_top)
            inner_grad.setColorAt(1.0, c_bot)
            painter.setPen(QPen(inner_grad, 1.2 * scale))
            painter.drawLine(
                QPointF(side * 1.0 * scale, -14 * scale),
                QPointF(side * 1.6 * scale, -length * 0.70 * scale),
            )
            painter.restore()

    def _draw_head(
        self,
        painter: QPainter,
        scale: float,
        primary: QColor,
        secondary: QColor,
        dim_factor: float,
    ) -> None:
        # Sculpted silhouette (gentle cheekbones & tapered chin)
        head = QPainterPath()
        head.moveTo(0, -30 * scale)
        head.cubicTo(24 * scale, -30 * scale, 37 * scale, -10 * scale, 35 * scale, 9 * scale)
        head.cubicTo(32 * scale, 26 * scale, 14 * scale, 35 * scale, 0, 36 * scale)
        head.cubicTo(-14 * scale, 35 * scale, -32 * scale, 26 * scale, -35 * scale, 9 * scale)
        head.cubicTo(-37 * scale, -10 * scale, -24 * scale, -30 * scale, 0, -30 * scale)

        head_grad = QLinearGradient(-28 * scale, -30 * scale, 28 * scale, 36 * scale)
        head_grad.setColorAt(0.0, QColor(56, 35, 74, int(242 * dim_factor)))
        head_grad.setColorAt(0.55, QColor(23, 16, 31, int(248 * dim_factor)))
        head_grad.setColorAt(1.0, QColor(9, 10, 18, int(252 * dim_factor)))

        rim = QColor(LUNAR_SILVER)
        rim.setAlpha(int(185 * dim_factor))
        painter.setPen(QPen(rim, 1.3 * scale))
        painter.setBrush(head_grad)
        painter.drawPath(head)

        # Delicate forehead crescent mark
        brow = QPainterPath()
        brow.moveTo(-4.0 * scale, -17.5 * scale)
        brow.quadTo(0, -14.5 * scale, 4.0 * scale, -17.5 * scale)
        brow_col = QColor(WARM_PEARL)
        brow_col.setAlpha(int(145 * dim_factor))
        painter.setPen(QPen(brow_col, 1.0 * scale))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(brow)

        # Luminous eyes with warm pearl catchlights
        blink = 1.0
        if self._state == CompanionState.IDLE and not self._reduced_motion:
            cycle = self._phase % 6.2
            if cycle > 5.95:
                blink = max(0.12, abs(6.08 - cycle) * 7.5)
        elif self._state == CompanionState.PAUSED:
            blink = 0.18

        eye_rx = 4.2 * scale
        eye_ry = (5.4 + self._smooth_energy * 1.1) * scale * blink

        for side in (-1, 1):
            ex = side * 12.2 * scale
            ey = 1.5 * scale

            # Soft iris glow
            iris_grad = QRadialGradient(ex, ey, eye_ry * 1.35)
            i_col = QColor(primary if self._state != CompanionState.ERROR else SOFT_ROSE)
            i_col.setAlpha(int(230 * dim_factor))
            iris_grad.setColorAt(0.0, QColor(WARM_PEARL))
            iris_grad.setColorAt(0.55, i_col)
            iris_grad.setColorAt(1.0, QColor(DEEP_VIOLET))

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(iris_grad)
            painter.drawEllipse(QPointF(ex, ey), eye_rx, eye_ry)

            # Warm pearl specular catchlight when open
            if blink > 0.45:
                catch = QColor(WARM_PEARL)
                catch.setAlpha(int(235 * dim_factor))
                painter.setBrush(catch)
                painter.drawEllipse(
                    QPointF(ex - 1.1 * scale, ey - 1.6 * scale),
                    1.25 * scale,
                    1.25 * scale,
                )

        # Delicate nose / vocal expression
        if self._state == CompanionState.SPEAKING:
            m_col = QColor(primary)
            m_col.setAlpha(230)
            painter.setPen(QPen(m_col, 1.5 * scale))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            wave_path = QPainterPath()
            half_w = 10.5 * scale
            amp = (1.2 + self._smooth_energy * 4.2) * scale
            for i in range(33):
                t = i / 32.0
                px = -half_w + t * (2.0 * half_w)
                env = math.sin(t * math.pi)
                py = 13.5 * scale + math.sin(t * 2.0 * math.pi + self._phase * 3.5) * amp * env
                if i == 0:
                    wave_path.moveTo(px, py)
                else:
                    wave_path.lineTo(px, py)
            painter.drawPath(wave_path)
        else:
            nose_col = QColor(secondary)
            nose_col.setAlpha(int(165 * dim_factor))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(nose_col)
            painter.drawEllipse(QPointF(0, 11.5 * scale), 1.8 * scale, 1.2 * scale)
