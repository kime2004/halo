from __future__ import annotations

import math
import time
from datetime import UTC, datetime

from PyQt6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QMouseEvent, QPainter, QPainterPath, QPaintEvent, QPen, QShowEvent
from PyQt6.QtWidgets import QWidget

from halo_app.core.models import HaloSignal, Mood, Presence, ResonanceLevel
from halo_app.ui.theme import (
    FACTION_ACCENTS,
    MOOD_LABELS,
    PRESENCE_LABELS,
    RESONANCE_LABELS,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    ui_font,
)
from halo_app.ui.halo_visuals import HaloVisualState, visual_seed, visual_target_for
from halo_app.ui.view_models import HaloRenderState
from halo_app.ui.windowing import configure_halo_window, disable_windows_frame


ANIMATION_INTERVAL_MS = 50
_TAU = math.tau

PEER_SLOTS: tuple[tuple[int, int], ...] = (
    (108, 86),
    (252, 104),
    (178, 176),
    (92, 252),
    (268, 262),
    (180, 318),
)


class HaloWidget(QWidget):
    settingsRequested = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self._rings: list[HaloRenderState] = []
        self._phase = 0.0
        self._drag_origin: QPoint | None = None
        self._hovered_halo_id: str | None = None
        self._ring_ages: dict[str, float] = {}
        self._visual_states: dict[str, HaloVisualState] = {}
        self._last_tick = time.monotonic()
        self._reduced_motion = False

        configure_halo_window(self)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(ANIMATION_INTERVAL_MS)

    def set_halos(self, rings: list[HaloRenderState]) -> None:
        self._rings = rings
        ring_ids = {ring.signal.halo_id for ring in rings}
        for ring in rings:
            halo_id = ring.signal.halo_id
            self._ring_ages.setdefault(halo_id, 0.0)
            if halo_id not in self._visual_states:
                target = visual_target_for(ring.signal)
                self._visual_states[halo_id] = HaloVisualState.from_target(target, visual_seed(halo_id))
        for halo_id in tuple(self._ring_ages):
            if halo_id not in ring_ids:
                del self._ring_ages[halo_id]
                self._visual_states.pop(halo_id, None)

        if self._hovered_halo_id and all(ring.signal.halo_id != self._hovered_halo_id for ring in rings):
            self._hovered_halo_id = None
        self.update()

    def set_reduced_motion(self, enabled: bool) -> None:
        if self._reduced_motion == enabled:
            return
        self._reduced_motion = enabled
        self.update()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        disable_windows_frame(self)

    def _tick(self) -> None:
        if not self._rings or not self.isVisible():
            return

        now = time.monotonic()
        elapsed = min(now - self._last_tick, 0.2)
        self._last_tick = now
        for halo_id in tuple(self._ring_ages):
            self._ring_ages[halo_id] += elapsed
        for render_state in self._rings:
            visual_state = self._visual_states.get(render_state.signal.halo_id)
            if visual_state is None:
                continue
            visual_state.step(visual_target_for(render_state.signal), elapsed, reduced_motion=self._reduced_motion)

        self._phase = (self._phase + (0.018 if self._reduced_motion else 0.035)) % _TAU
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.fillRect(self.rect(), Qt.GlobalColor.transparent)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)

        self._draw_interactive_surfaces(painter)
        self._draw_resonance_field(painter)

        for index, render_state in enumerate(self._rings):
            self._draw_halo(painter, index, render_state)

        hovered = self._hovered_ring()
        if hovered is not None:
            self._draw_hover_card(painter, hovered[0], hovered[1])

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return

        point = event.position().toPoint()
        if not self._is_drag_surface_point(point):
            return

        self._drag_origin = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
        self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_origin = None
        self._sync_cursor(event.position().toPoint())

    def leaveEvent(self, _event: QEvent) -> None:
        if self._hovered_halo_id is not None:
            self._hovered_halo_id = None
            self.update()
        if self._drag_origin is None:
            self.setCursor(Qt.CursorShape.ArrowCursor)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_origin is not None:
            self.move(event.globalPosition().toPoint() - self._drag_origin)
            return

        point = event.position().toPoint()
        self._sync_cursor(point)
        if self._is_hover_card_point(point):
            return

        signal = self._signal_at(point)
        if signal is None:
            if self._hovered_halo_id is not None:
                self._hovered_halo_id = None
                self.update()
            return

        if signal.halo_id != self._hovered_halo_id:
            self._hovered_halo_id = signal.halo_id
            self.update()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return

        point = event.position().toPoint()
        render_state = self._render_state_at(point)
        if render_state is None or not render_state.is_self:
            return

        self._drag_origin = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.settingsRequested.emit()
        event.accept()

    def _draw_interactive_surfaces(self, painter: QPainter) -> None:
        # Layered Windows only receive mouse events over non-zero alpha pixels.
        # Alpha 1 keeps rectangular halo hitboxes interactive without visible fill.
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 1))
        for index in range(len(self._rings)):
            painter.drawRoundedRect(QRectF(self._hitbox_for(index)), 22, 22)

    def _draw_resonance_field(self, painter: QPainter) -> None:
        if not self._rings:
            return

        self_center = self._center_for(0)
        self_visual = self._visual_states.get(self._rings[0].signal.halo_id)
        if self_visual is not None:
            self._draw_self_resonance_waves(painter, self_center, self_visual)

        if len(self._rings) == 1:
            return

        for index in range(1, len(self._rings)):
            peer_center = self._center_for(index)
            peer_visual = self._visual_states.get(self._rings[index].signal.halo_id)
            if peer_visual is None:
                continue
            self._draw_peer_interference(painter, peer_center, peer_visual, index)
            self._draw_resonance_trace(painter, self_center, peer_center, peer_visual, index)

    def _draw_self_resonance_waves(self, painter: QPainter, center: QPointF, visual: HaloVisualState) -> None:
        strength = visual.field_alpha
        if strength <= 0.01:
            return

        base = visual.color()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for layer in range(3):
            progress = 0.18 if self._reduced_motion else (self._phase / _TAU + layer * 0.34) % 1.0
            radius_x = 50 + layer * 18 + progress * 12
            radius_y = 31 + layer * 11 + progress * 8
            alpha = _alpha(44 * strength * (1.0 - progress * 0.58))
            if alpha <= 0:
                continue

            color = _mix_color(base, QColor(255, 244, 205), 0.42)
            color.setAlpha(alpha)
            painter.setPen(QPen(color, 0.85 + layer * 0.18))
            painter.drawEllipse(QRectF(center.x() - radius_x, center.y() - radius_y, radius_x * 2, radius_y * 2))

    def _draw_peer_interference(self, painter: QPainter, center: QPointF, visual: HaloVisualState, index: int) -> None:
        signal = self._rings[index].signal
        fade = self._appearance_for(signal.halo_id)
        alpha_scale = self._alpha_for(signal, False) / 255.0 * fade
        strength = visual.field_alpha * alpha_scale
        if strength <= 0.01:
            return

        color = _mix_color(visual.color(), QColor(255, 241, 204), 0.34)
        count = 1 if self._reduced_motion else 2
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for ordinal in range(count):
            motion = math.sin(visual.phase * (1.2 + ordinal * 0.17) + index * 0.9)
            radius_x = 43 + ordinal * 7
            radius_y = 28 + ordinal * 5
            rect = QRectF(center.x() - radius_x, center.y() - radius_y, radius_x * 2, radius_y * 2)
            arc_color = QColor(color)
            arc_color.setAlpha(_alpha(74 * strength * (0.85 + ordinal * 0.18)))
            start = int((math.degrees(visual.phase) * 0.46 + index * 61 + ordinal * 154 + motion * visual.disorder * 42) * 16)
            span = int((18 + visual.interference_span * 0.44) * (0.74 + abs(motion) * 0.26) * 16)
            painter.setPen(_rounded_pen(arc_color, 0.95 + ordinal * 0.26))
            painter.drawArc(rect, start, span)

    def _draw_resonance_trace(
        self,
        painter: QPainter,
        self_center: QPointF,
        peer_center: QPointF,
        visual: HaloVisualState,
        index: int,
    ) -> None:
        signal = self._rings[index].signal
        fade = self._appearance_for(signal.halo_id)
        alpha_scale = self._alpha_for(signal, False) / 255.0 * fade
        phase_match = max(0.0, math.sin(self._phase * 1.65 + visual.phase + index * 0.8))
        alignment = 0.22 if self._reduced_motion else phase_match**7
        strength = visual.field_alpha * alpha_scale * alignment
        if strength <= 0.012:
            return

        dx = peer_center.x() - self_center.x()
        dy = peer_center.y() - self_center.y()
        distance = math.hypot(dx, dy)
        if distance <= 1.0:
            return

        tx = dx / distance
        ty = dy / distance
        nx = -ty
        ny = tx
        mid = QPointF((self_center.x() + peer_center.x()) / 2, (self_center.y() + peer_center.y()) / 2)
        curl = 18 + 9 * math.sin(visual.phase * 1.3 + index)
        start = QPointF(mid.x() - tx * 24 + nx * curl, mid.y() - ty * 24 + ny * curl)
        control_a = QPointF(mid.x() - tx * 7 + nx * (curl + 17), mid.y() - ty * 7 + ny * (curl + 17))
        control_b = QPointF(mid.x() + tx * 12 + nx * (curl - 9), mid.y() + ty * 12 + ny * (curl - 9))
        end = QPointF(mid.x() + tx * 28 + nx * (curl * 0.18), mid.y() + ty * 28 + ny * (curl * 0.18))

        path = QPainterPath(start)
        path.cubicTo(control_a, control_b, end)
        trace = _mix_color(visual.color(), QColor(255, 244, 204), 0.48)
        trace.setAlpha(_alpha(78 * strength))
        painter.setPen(_rounded_pen(trace, 0.9))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)

    def _draw_halo(self, painter: QPainter, index: int, render_state: HaloRenderState) -> None:
        signal = render_state.signal
        center = self._center_for(index)
        visual = self._visual_states.get(signal.halo_id)
        if visual is None:
            target = visual_target_for(signal)
            visual = HaloVisualState.from_target(target, visual_seed(signal.halo_id))
            self._visual_states[signal.halo_id] = visual

        color = visual.color()

        fade = self._appearance_for(signal.halo_id)
        alpha_scale = self._alpha_for(signal, render_state.is_self) / 255.0 * fade
        if not self._reduced_motion and visual.flicker > 0.0:
            flicker = 1.0 - visual.flicker * (0.45 + 0.55 * abs(math.sin(visual.phase * 5.0 + index)))
            alpha_scale *= max(0.0, flicker)

        wobble = 0.0 if self._reduced_motion else math.sin(visual.phase * 1.7 + index * 0.63) * visual.wobble
        radius_x = visual.radius + wobble
        radius_y = radius_x * 0.43
        rect = QRectF(-radius_x, -radius_y, radius_x * 2, radius_y * 2)
        is_hovered = signal.halo_id == self._hovered_halo_id

        painter.save()
        painter.translate(center)
        scale = 1.0 if self._reduced_motion else 0.92 + fade * 0.08
        painter.scale(scale, scale)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        self._draw_halo_aura(painter, rect, color, visual, alpha_scale, is_hovered)
        self._draw_halo_afterglow(painter, rect, color, visual, alpha_scale, is_hovered)
        self._draw_halo_body(painter, rect, color, visual, alpha_scale, render_state.is_self, is_hovered)
        self._draw_interference_arcs(painter, rect, color, visual, alpha_scale, is_hovered)
        self._draw_surface_highlight(painter, rect, color, visual, alpha_scale, is_hovered)
        self._draw_halo_sparks(painter, rect, color, visual, alpha_scale)
        self._draw_law_trace(painter, rect, visual, alpha_scale, render_state.is_self)

        painter.restore()

    def _draw_halo_aura(
        self,
        painter: QPainter,
        rect: QRectF,
        color: QColor,
        visual: HaloVisualState,
        alpha_scale: float,
        is_hovered: bool,
    ) -> None:
        aura = _mix_color(color, QColor(255, 239, 197), 0.36)
        hover = 1.18 if is_hovered else 1.0
        layers = (
            (18.0, 0.10),
            (12.0, 0.18),
            (7.0, 0.34),
            (3.0, 0.62),
        )
        for expansion, opacity in layers:
            layer_color = QColor(aura)
            layer_color.setAlpha(_alpha(255 * visual.aura_alpha * alpha_scale * hover * opacity))
            painter.setPen(QPen(layer_color, visual.glow_width + expansion * 0.34))
            painter.drawEllipse(rect.adjusted(-expansion * 0.72, -expansion * 0.32, expansion * 0.72, expansion * 0.32))

    def _draw_halo_afterglow(
        self,
        painter: QPainter,
        rect: QRectF,
        color: QColor,
        visual: HaloVisualState,
        alpha_scale: float,
        is_hovered: bool,
    ) -> None:
        afterglow = QColor(color)
        afterglow.setAlpha(_alpha(255 * visual.afterglow_alpha * alpha_scale * (1.22 if is_hovered else 1.0)))
        painter.setPen(QPen(afterglow, visual.glow_width))
        painter.drawEllipse(rect.adjusted(-1.8, -0.8, 1.8, 0.8))

        inner_glow = _mix_color(color, QColor(255, 255, 244), 0.38)
        inner_glow.setAlpha(_alpha(105 * visual.afterglow_alpha * alpha_scale))
        painter.setPen(QPen(inner_glow, max(1.3, visual.glow_width * 0.34)))
        painter.drawEllipse(rect.adjusted(2.4, 1.2, -2.4, -1.2))

    def _draw_halo_body(
        self,
        painter: QPainter,
        rect: QRectF,
        color: QColor,
        visual: HaloVisualState,
        alpha_scale: float,
        is_self: bool,
        is_hovered: bool,
    ) -> None:
        body = _mix_color(color, QColor(255, 246, 214), 0.24)
        body.setAlpha(_alpha(255 * visual.body_alpha * alpha_scale))
        painter.setPen(_rounded_pen(body, visual.ring_width + (0.35 if is_hovered else 0.0)))
        painter.drawEllipse(rect)

        inner = QColor(255, 248, 220)
        inner.setAlpha(_alpha((125 if is_self else 92) * alpha_scale))
        painter.setPen(QPen(inner, 0.72))
        painter.drawEllipse(rect.adjusted(3.2, 1.6, -3.2, -1.6))

        outer = _mix_color(color, QColor(255, 255, 248), 0.56)
        outer.setAlpha(_alpha(110 * alpha_scale))
        painter.setPen(QPen(outer, 0.65))
        painter.drawEllipse(rect.adjusted(-3.0, -1.2, 3.0, 1.2))

    def _draw_interference_arcs(
        self,
        painter: QPainter,
        rect: QRectF,
        color: QColor,
        visual: HaloVisualState,
        alpha_scale: float,
        is_hovered: bool,
    ) -> None:
        count = 2 if self._reduced_motion else 5
        for ordinal in range(count):
            wave = math.sin(visual.phase * (1.1 + ordinal * 0.13) + ordinal * 2.1)
            presence = 1.0 if ordinal < visual.interference_count else max(0.0, visual.interference_count + 1.0 - ordinal)
            arc_alpha = _alpha(
                255
                * visual.interference_alpha
                * alpha_scale
                * (1.16 if is_hovered else 1.0)
                * (0.68 + abs(wave) * 0.32)
                * presence
            )
            if arc_alpha <= 0:
                continue

            arc_color = _mix_color(color, QColor(255, 252, 232), 0.32)
            arc_color.setAlpha(arc_alpha)
            rect_offset = 1.4 + ordinal * 1.45
            arc_rect = rect.adjusted(-rect_offset, -rect_offset * 0.38, rect_offset, rect_offset * 0.38)
            drift = wave * visual.disorder * 54.0
            start = int((math.degrees(visual.phase) * (0.26 + ordinal * 0.035) + ordinal * 74.0 + drift) * 16)
            span = int(visual.interference_span * (0.72 + abs(wave) * 0.34) * 16)
            painter.setPen(_rounded_pen(arc_color, max(0.72, visual.ring_width * 0.34)))
            painter.drawArc(arc_rect, start, span)

    def _draw_surface_highlight(
        self,
        painter: QPainter,
        rect: QRectF,
        color: QColor,
        visual: HaloVisualState,
        alpha_scale: float,
        is_hovered: bool,
    ) -> None:
        pulse = 0.74 + 0.26 * math.sin(visual.phase * 1.4)
        alpha = _alpha(255 * visual.highlight_alpha * alpha_scale * pulse * (1.18 if is_hovered else 1.0))
        if alpha <= 0:
            return

        highlight = _mix_color(color, QColor(255, 255, 244), 0.68)
        highlight.setAlpha(alpha)
        start = int((math.degrees(visual.phase) * 0.82 + 34) * 16)
        painter.setPen(_rounded_pen(highlight, max(1.45, visual.ring_width * 0.52)))
        painter.drawArc(rect.adjusted(-0.4, -0.2, 0.4, 0.2), start, 18 * 16)

        angle = visual.phase * 0.82 + 0.58
        point = QPointF(math.cos(angle) * rect.width() / 2, math.sin(angle) * rect.height() / 2)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(highlight)
        painter.drawEllipse(point, max(1.1, visual.ring_width * 0.28), max(0.8, visual.ring_width * 0.18))

    def _draw_halo_sparks(self, painter: QPainter, rect: QRectF, color: QColor, visual: HaloVisualState, alpha_scale: float) -> None:
        density = 8 + int(max(0.0, visual.afterglow_alpha + visual.interference_alpha) * 18)
        if self._reduced_motion:
            density = min(density, 5)

        spark = _mix_color(color, QColor(255, 248, 226), 0.45)
        for ordinal in range(density):
            seed = (ordinal + 1) * 12.9898
            phase = visual.phase * (0.18 + ordinal * 0.013)
            angle = (seed + phase) % _TAU
            side_bias = 1.0 if ordinal % 3 else -1.0
            radius_x = rect.width() / 2 + 7.0 + (ordinal % 5) * 2.2
            radius_y = rect.height() / 2 + 3.0 + (ordinal % 4) * 1.4
            x = math.cos(angle) * radius_x
            y = math.sin(angle) * radius_y + side_bias * math.sin(seed) * 2.5
            twinkle = 0.38 + 0.62 * abs(math.sin(seed + visual.phase * 2.4))
            alpha = _alpha(150 * alpha_scale * visual.afterglow_alpha * twinkle)
            if alpha <= 2:
                continue

            spark.setAlpha(alpha)
            size = 0.78 + (ordinal % 4) * 0.24
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(spark)
            painter.drawEllipse(QPointF(x, y), size, size)

    def _draw_law_trace(self, painter: QPainter, rect: QRectF, visual: HaloVisualState, alpha_scale: float, is_self: bool) -> None:
        if not is_self or self._reduced_motion:
            return

        progress = (visual.scan_phase / _TAU) % 1.0
        glint = max(0.0, 1.0 - abs(progress - 0.18) / 0.035)
        if glint <= 0.0:
            return

        trace = QColor(230, 42, 36, _alpha(86 * alpha_scale * glint))
        painter.setPen(QPen(trace, 0.75))
        painter.drawLine(QPointF(rect.left() - 9, 0), QPointF(rect.left() - 2, 0))
        painter.drawLine(QPointF(rect.right() + 2, 0), QPointF(rect.right() + 9, 0))
        painter.drawLine(QPointF(0, rect.top() - 6), QPointF(0, rect.top() - 1))
        painter.drawLine(QPointF(0, rect.bottom() + 1), QPointF(0, rect.bottom() + 6))

    def _signal_at(self, point: QPoint) -> HaloSignal | None:
        render_state = self._render_state_at(point)
        return render_state.signal if render_state is not None else None

    def _render_state_at(self, point: QPoint) -> HaloRenderState | None:
        for index, render_state in enumerate(self._rings):
            if self._hitbox_for(index).contains(point):
                return render_state
        return None

    def _hovered_ring(self) -> tuple[int, HaloRenderState] | None:
        if self._hovered_halo_id is None:
            return None

        for index, render_state in enumerate(self._rings):
            if render_state.signal.halo_id == self._hovered_halo_id:
                return index, render_state
        return None

    def _draw_hover_card(self, painter: QPainter, index: int, render_state: HaloRenderState) -> None:
        signal = render_state.signal
        card = self._card_rect_for(index)
        visual = self._visual_states.get(signal.halo_id)
        accent = visual.color() if visual is not None else QColor(signal.halo_color)
        if not accent.isValid():
            accent = QColor("#FFD700")

        shadow = QRectF(card)
        shadow.translate(0, 4)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 70))
        painter.drawRoundedRect(shadow, 9, 9)

        painter.setBrush(QColor(13, 17, 22, 238))
        border = QColor(accent)
        border.setAlpha(174)
        painter.setPen(QPen(border, 1.2))
        painter.drawRoundedRect(card, 9, 9)

        accent_line = QRectF(card.left() + 12, card.top() + 10, card.width() - 24, 2)
        line_color = QColor(accent)
        line_color.setAlpha(170)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(line_color)
        painter.drawRoundedRect(accent_line, 1, 1)

        status = _status_label(signal)
        self._draw_name_line(
            painter,
            signal.name,
            render_state.law_mark,
            QRectF(card.left() + 14, card.top() + 22, card.width() - 132, 20),
        )
        self._draw_elided_text(
            painter,
            status,
            QRectF(card.right() - 116, card.top() + 22, 102, 20),
            TEXT_PRIMARY,
            11,
            bold=True,
            alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
        )

        self._draw_elided_text(
            painter,
            signal.activity,
            QRectF(card.left() + 14, card.top() + 45, card.width() - 28, 18),
            TEXT_PRIMARY,
            12,
        )

        detail = signal.detail.strip() or "상세 정보 숨김"
        self._draw_elided_text(
            painter,
            detail,
            QRectF(card.left() + 14, card.top() + 65, card.width() - 28, 18),
            TEXT_SECONDARY,
            12,
        )

        resonance = RESONANCE_LABELS.get(signal.resonance_level, signal.resonance_level.value)
        meta = f"{self._relative_time(signal.emitted_at)} · {resonance}"
        self._draw_elided_text(
            painter,
            meta,
            QRectF(card.left() + 14, card.top() + 85, card.width() - 28, 17),
            TEXT_MUTED,
            11,
            weight=QFont.Weight.Medium,
        )

        self._draw_faction_row(painter, QRectF(card.left() + 14, card.top() + 105, card.width() - 28, 17), signal)

    def _draw_name_line(self, painter: QPainter, name: str, law_mark: str, rect: QRectF) -> None:
        name_font = ui_font(13, bold=True)
        mark_font = ui_font(11, weight=QFont.Weight.Medium)
        name_metrics = QFontMetrics(name_font)
        mark_metrics = QFontMetrics(mark_font)
        separator = "  "
        mark_width = mark_metrics.horizontalAdvance(separator + law_mark) if law_mark else 0
        name_width = max(16, int(rect.width()) - mark_width)

        painter.setFont(name_font)
        painter.setPen(QColor(TEXT_PRIMARY))
        painter.drawText(
            rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            name_metrics.elidedText(name, Qt.TextElideMode.ElideRight, name_width),
        )

        if not law_mark:
            return

        drawn_name = name_metrics.elidedText(name, Qt.TextElideMode.ElideRight, name_width)
        x = rect.left() + name_metrics.horizontalAdvance(drawn_name) + 7
        mark_rect = QRectF(x, rect.top(), max(0, rect.right() - x), rect.height())
        color = QColor(TEXT_MUTED)
        color.setAlpha(150)
        painter.setFont(mark_font)
        painter.setPen(color)
        painter.drawText(mark_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, law_mark)

    def _draw_faction_row(self, painter: QPainter, bounds: QRectF, signal: HaloSignal) -> None:
        font = ui_font(11, weight=QFont.Weight.Medium)
        metrics = QFontMetrics(font)
        painter.setFont(font)

        x = bounds.left()
        for faction in signal.factions:
            text = faction.value
            width = metrics.horizontalAdvance(text) + 17
            if x + width > bounds.right():
                break

            accent = QColor(FACTION_ACCENTS[faction])
            accent.setAlpha(210)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(accent)
            painter.drawEllipse(QPointF(x + 4, bounds.center().y()), 3.0, 3.0)
            painter.setPen(QColor(TEXT_SECONDARY))
            painter.drawText(
                QRectF(x + 12, bounds.top(), width - 12, bounds.height()),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                text,
            )
            x += width + 8

    def _draw_elided_text(
        self,
        painter: QPainter,
        text: str,
        rect: QRectF,
        color: str,
        size: int,
        *,
        bold: bool = False,
        weight: QFont.Weight | None = None,
        alignment: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
    ) -> None:
        font = ui_font(size, bold=bold, weight=weight)
        metrics = QFontMetrics(font)
        painter.setFont(font)
        painter.setPen(QColor(color))
        painter.drawText(
            rect,
            alignment,
            metrics.elidedText(text, Qt.TextElideMode.ElideRight, int(rect.width())),
        )

    def _sync_cursor(self, point: QPoint) -> None:
        if self._is_drag_surface_point(point):
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)

    def _is_drag_surface_point(self, point: QPoint) -> bool:
        return self._signal_at(point) is not None or self._is_hover_card_point(point)

    def _is_hover_card_point(self, point: QPoint) -> bool:
        hovered = self._hovered_ring()
        if hovered is None:
            return False
        return self._card_rect_for(hovered[0]).contains(QPointF(point))

    def _center_for(self, index: int) -> QPointF:
        if index == 0:
            return QPointF(self.width() / 2, self.height() - 78)

        peer_index = index - 1
        if peer_index < len(PEER_SLOTS):
            x, y = PEER_SLOTS[peer_index]
            return QPointF(x, y)

        overflow = peer_index - len(PEER_SLOTS)
        return QPointF(76 + (overflow % 3) * 104, 92 + (overflow // 3) * 88)

    def _hitbox_for(self, index: int) -> QRect:
        center = self._center_for(index)
        width = 126 if index == 0 else 118
        height = 126 if index == 0 else 112
        return QRect(int(center.x() - width / 2), int(center.y() - height / 2), width, height)

    def _card_rect_for(self, index: int) -> QRectF:
        hitbox = self._hitbox_for(index)
        card_width = 280
        card_height = 126

        right_x = hitbox.right() + 10
        left_x = hitbox.left() - card_width - 10
        if right_x + card_width <= self.width() - 8:
            card_x = right_x
        elif left_x >= 8:
            card_x = left_x
        else:
            card_x = min(max(hitbox.center().x() - card_width // 2, 8), self.width() - card_width - 8)

        card_y = int(self._center_for(index).y() - card_height / 2)
        card_y = min(max(card_y, 8), self.height() - card_height - 8)
        return QRectF(card_x, card_y, card_width, card_height)

    def _alpha_for(self, signal: HaloSignal, is_self: bool) -> int:
        if signal.mood == Mood.DISCONNECTED:
            return 118 if is_self else 92
        if signal.presence is Presence.SILENT:
            return 74 if is_self else 54
        if signal.resonance_level is ResonanceLevel.LIMITED:
            return 142 if is_self else 112
        if signal.mood == Mood.AWAY:
            return 96 if not is_self else 135
        return 232 if is_self else 190

    def _appearance_for(self, halo_id: str) -> float:
        if self._reduced_motion:
            return 1.0
        age = self._ring_ages.get(halo_id, 0.3)
        progress = min(1.0, age / 0.3)
        return 1.0 - (1.0 - progress) * (1.0 - progress)

    def _relative_time(self, emitted_at: datetime) -> str:
        if emitted_at.tzinfo is None:
            emitted_at = emitted_at.replace(tzinfo=UTC)
        seconds = max(0, int((datetime.now(UTC) - emitted_at).total_seconds()))
        if seconds < 5:
            return "방금 수신"
        if seconds < 60:
            return f"{seconds}초 전"
        minutes = seconds // 60
        if minutes < 60:
            return f"{minutes}분 전"
        return f"{minutes // 60}시간 전"


def _alpha(value: float) -> int:
    return max(0, min(255, int(round(value))))


def _mix_color(left: QColor, right: QColor, amount: float) -> QColor:
    clamped = max(0.0, min(1.0, amount))
    inverse = 1.0 - clamped
    return QColor(
        _alpha(left.redF() * 255.0 * inverse + right.redF() * 255.0 * clamped),
        _alpha(left.greenF() * 255.0 * inverse + right.greenF() * 255.0 * clamped),
        _alpha(left.blueF() * 255.0 * inverse + right.blueF() * 255.0 * clamped),
    )


def _rounded_pen(color: QColor, width: float) -> QPen:
    pen = QPen(color, width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    return pen


def _status_label(signal: HaloSignal) -> str:
    presence = PRESENCE_LABELS.get(signal.presence, signal.presence.value)
    mood = MOOD_LABELS.get(signal.mood, signal.mood.value)
    if presence == mood:
        return presence
    return f"{presence} · {mood}"
