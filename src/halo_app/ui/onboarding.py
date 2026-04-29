from __future__ import annotations

import math
from pathlib import Path

from PyQt6.QtCore import QEasingCurve, QElapsedTimer, QEvent, QPointF, QRect, QRectF, QSize, Qt, QTimer, QVariantAnimation, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QEnterEvent, QFont, QFontMetricsF, QLinearGradient, QRadialGradient, QPainter, QPainterPath, QPaintEvent, QPen, QPixmap
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import (
    QAbstractButton,
    QDialog,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from halo_app.core.models import DEFAULT_DISPLAY_NAME, Faction
from halo_app.ui.theme import FACTION_ACCENTS, faction_symbol_path, hex_to_rgb, ritual_font, ritual_font_family_css, ui_font, ui_font_family_css
from halo_app.ui.windowing import configure_onboarding_window

_THE_RAW_BACKGROUND_PATH = Path(__file__).resolve().parents[1] / "assets" / "the_raw.png"
_RITUAL_DURATION_MS = 2280


class OnboardingDialog(QDialog):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("율법")
        configure_onboarding_window(self)
        self._background = QPixmap(str(_THE_RAW_BACKGROUND_PATH))
        self._ritual_progress = 0.0
        self._ritual_clock = QElapsedTimer()
        self._ritual_timer = QTimer(self)
        self._ritual_timer.setInterval(16)
        self._ritual_timer.timeout.connect(self._advance_ritual)
        self.setStyleSheet(
            f"""
            QDialog {{
                color: #F3EDD8;
                font-family: {ui_font_family_css()};
            }}
            QLabel#title {{
                color: #FFF1B8;
                font-family: {ritual_font_family_css()};
                font-size: 27px;
                font-weight: 400;
            }}
            QWidget#controlPlate {{
                background: rgba(4, 6, 10, 178);
                border: none;
                border-top: 1px solid rgba(255, 239, 190, 62);
                border-bottom: 1px solid rgba(255, 239, 190, 62);
            }}
            QLabel#fieldLabel {{
                color: rgba(255, 241, 184, 205);
                font-size: 14px;
                font-weight: 500;
            }}
            QLineEdit {{
                background: rgba(5, 7, 10, 92);
                border: none;
                border-bottom: 1px solid rgba(255, 209, 92, 150);
                border-radius: 0;
                color: #F5EFD9;
                font-size: 13px;
                font-weight: 500;
                min-height: 31px;
                padding: 2px 8px 4px 8px;
                selection-background-color: #B33029;
            }}
            QLineEdit:focus {{
                border-bottom: 2px solid rgba(255, 216, 102, 232);
            }}
            """
        )

        title = _RitualTitle("율법")

        self._name = QLineEdit()
        self._name.setPlaceholderText(DEFAULT_DISPLAY_NAME)
        self._name.setMinimumWidth(188)
        self._faction_selector = _RitualFactionRail((Faction.LEX,))

        name_label = QLabel("이름")
        name_label.setObjectName("fieldLabel")
        faction_label = QLabel("율회")
        faction_label.setObjectName("fieldLabel")

        self._buttons = QWidget()
        self._buttons.setObjectName("buttonRow")
        buttons_layout = QHBoxLayout(self._buttons)
        buttons_layout.setContentsMargins(0, 0, 0, 0)
        buttons_layout.setSpacing(8)
        self._cancel_button = _RitualActionButton("물러난다", "retreat")
        self._ok_button = _RitualActionButton("수용한다", "accept")
        self._cancel_button.clicked.connect(self.reject)
        self._ok_button.clicked.connect(self.accept)
        buttons_layout.addStretch(1)
        buttons_layout.addWidget(self._cancel_button)
        buttons_layout.addWidget(self._ok_button)
        self._faction_selector.changed.connect(self._sync_button_state)

        self._form = QWidget()
        self._form.setObjectName("controlPlate")
        self._form_opacity = QGraphicsOpacityEffect(self._form)
        self._form_opacity.setOpacity(1.0)
        self._form.setGraphicsEffect(self._form_opacity)
        self._form.setMaximumWidth(640)
        self._form.setMinimumHeight(126)
        self._form.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        identity_group = QWidget()
        identity_layout = QVBoxLayout(identity_group)
        identity_layout.setContentsMargins(0, 0, 0, 0)
        identity_layout.setSpacing(6)
        identity_layout.addWidget(name_label)
        identity_layout.addWidget(self._name)

        faction_group = QWidget()
        faction_layout = QVBoxLayout(faction_group)
        faction_layout.setContentsMargins(0, 0, 0, 0)
        faction_layout.setSpacing(6)
        faction_layout.addWidget(faction_label)
        faction_layout.addWidget(self._faction_selector)

        fields_layout = QHBoxLayout()
        fields_layout.setContentsMargins(0, 0, 0, 0)
        fields_layout.setSpacing(18)
        fields_layout.addWidget(identity_group, 0)
        fields_layout.addWidget(faction_group, 1)

        form_layout = QVBoxLayout(self._form)
        form_layout.setContentsMargins(24, 14, 24, 14)
        form_layout.setSpacing(10)
        form_layout.addLayout(fields_layout)
        form_layout.addWidget(self._buttons)
        form_layout.setAlignment(self._buttons, Qt.AlignmentFlag.AlignRight)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(42, 30, 42, 30)
        layout.setSpacing(8)
        layout.addWidget(title)
        layout.addStretch(1)
        layout.addWidget(self._form, 0, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom)
        self._sync_button_state()

    def name(self) -> str:
        return self._name.text().strip() or DEFAULT_DISPLAY_NAME

    def factions(self) -> tuple[Faction, ...]:
        return self._faction_selector.factions()

    def accept(self) -> None:
        if self._ritual_timer.isActive():
            return
        if not self._faction_selector.has_selection():
            return

        self._form.setEnabled(False)
        self._ritual_progress = 0.0
        self._ritual_clock.start()
        self._ritual_timer.start()
        self._advance_ritual()

    def _sync_button_state(self, *_args: object) -> None:
        self._ok_button.setEnabled(self._faction_selector.has_selection())
        self.update()

    def _advance_ritual(self) -> None:
        elapsed = self._ritual_clock.elapsed()
        self._ritual_progress = min(1.0, elapsed / _RITUAL_DURATION_MS)

        input_drop = _ease_out_cubic(_segment(self._ritual_progress, 0.0, 0.055))
        settle_drop = _ease_in_out_sine(_segment(self._ritual_progress, 0.26, 0.58))
        final_drop = _ease_out_cubic(_segment(self._ritual_progress, 0.92, 1.0))
        self._form_opacity.setOpacity(max(0.48, 1.0 - input_drop * 0.24 - settle_drop * 0.12 - final_drop * 0.16))

        self.update()
        if elapsed < _RITUAL_DURATION_MS:
            return

        self._ritual_timer.stop()
        super().accept()

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        bounds = self.rect()

        if self._background.isNull():
            painter.fillRect(bounds, QColor("#090B0F"))
        else:
            painter.drawPixmap(bounds, self._background, _cover_source_rect(self._background, bounds))

        top = QLinearGradient(0, 0, 0, self.height())
        top.setColorAt(0.0, QColor(3, 4, 7, 154))
        top.setColorAt(0.40, QColor(5, 6, 9, 48))
        top.setColorAt(1.0, QColor(1, 2, 5, 204))
        painter.fillRect(bounds, QBrush(top))

        side = QLinearGradient(0, 0, self.width(), 0)
        side.setColorAt(0.0, QColor(0, 0, 0, 122))
        side.setColorAt(0.5, QColor(0, 0, 0, 12))
        side.setColorAt(1.0, QColor(0, 0, 0, 122))
        painter.fillRect(bounds, QBrush(side))

        self._draw_base_axis(painter)
        self._draw_ritual(painter)

    def _draw_base_axis(self, painter: QPainter) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        center_x = self.width() * 0.5
        top_y = self.height() * 0.18
        bottom_y = self.height() * 0.72

        line = QLinearGradient(center_x, top_y, center_x, bottom_y)
        line.setColorAt(0.0, QColor(255, 42, 28, 0))
        line.setColorAt(0.48, QColor(255, 56, 38, 28))
        line.setColorAt(0.56, QColor(255, 214, 90, 22))
        line.setColorAt(1.0, QColor(255, 214, 90, 0))
        painter.setPen(QPen(QBrush(line), 0.8))
        painter.drawLine(QPointF(center_x, top_y), QPointF(center_x, bottom_y))

        threshold = QLinearGradient(0, self.height() * 0.69, self.width(), self.height() * 0.69)
        threshold.setColorAt(0.0, QColor(255, 30, 20, 0))
        threshold.setColorAt(0.5, QColor(255, 52, 34, 22))
        threshold.setColorAt(1.0, QColor(255, 30, 20, 0))
        painter.fillRect(0, int(self.height() * 0.69), self.width(), 2, QBrush(threshold))

    def _draw_ritual(self, painter: QPainter) -> None:
        progress = self._ritual_progress
        if progress <= 0.0:
            return

        axis = _ease_out_quart(_segment(progress, 0.05, 0.20))
        scan = _ease_in_out_sine(_segment(progress, 0.08, 0.28))
        precharge = _ease_out_cubic(_segment(progress, 0.14, 0.31)) * (1.0 - _segment(progress, 0.34, 0.46))
        arc_a = _ease_in_out_sine(_segment(progress, 0.21, 0.52))
        arc_b = _ease_in_out_sine(_segment(progress, 0.29, 0.60))
        closure = _ease_in_out_sine(_segment(progress, 0.46, 0.70))
        settle = _segment(progress, 0.60, 0.82)
        settle_wave = math.sin(settle * math.pi * 3.0) * pow(1.0 - settle, 2) if 0.0 < settle < 1.0 else 0.0
        breath_primary = _sine_pulse(_segment(progress, 0.66, 0.84))
        breath_secondary = _sine_pulse(_segment(progress, 0.81, 0.94)) * 0.52
        breath = max(breath_primary, breath_secondary)
        lock = _ease_out_quart(_segment(progress, 0.78, 0.92))
        fade = 1.0 - _ease_out_cubic(_segment(progress, 0.94, 1.0))

        if axis > 0.0:
            self._draw_active_axis(painter, axis * fade * (1.0 - lock * 0.55), scan)

        center = QPointF(self.width() * 0.50, self.height() * 0.43)
        jitter = settle_wave * 2.4
        rect = QRectF(center.x() - 78.0 - jitter, center.y() - 41.0 + jitter * 0.28, 156.0 + jitter * 2.0, 82.0 - jitter * 0.56)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        ring_visibility = max(precharge, arc_a, arc_b, closure, breath, lock) * fade
        if ring_visibility <= 0.0:
            return

        if precharge > 0.0:
            self._draw_precharge_arcs(painter, rect, precharge * fade)

        glow_strength = max(closure * 0.45, breath) * fade
        if glow_strength > 0.0:
            expand = 2.0 + 5.0 * breath
            glow_rect = rect.adjusted(-expand, -expand * 0.55, expand, expand * 0.55)
            painter.setPen(QPen(QColor(255, 214, 90, int(34 * glow_strength)), 7.0 + 2.0 * breath))
            painter.drawEllipse(glow_rect)
            painter.setPen(QPen(QColor(255, 214, 90, int(14 * glow_strength)), 18.0 + 7.0 * breath))
            painter.drawEllipse(glow_rect.adjusted(-2.0, -1.0, 2.0, 1.0))

        guide_alpha = int((26 + 86 * closure + 60 * lock) * max(closure, lock, precharge * 0.34) * fade)
        if guide_alpha > 0:
            painter.setPen(QPen(QColor(255, 241, 184, guide_alpha), 0.9 + closure * 0.45 + lock * 0.35))
            painter.drawEllipse(rect)

        active_alpha = int(235 * max(arc_a, arc_b) * fade * (1.0 - lock * 0.42))
        if active_alpha > 0:
            pen = QPen(QColor(255, 214, 90, active_alpha), 1.6 + 0.8 * closure)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)

            gap_close = closure
            arc_breathe = math.sin(progress * math.pi * 4.0) * 1.8 * (1.0 - lock) * max(arc_a, arc_b)
            arc_a_span = 120.0 * arc_a + 69.0 * gap_close
            arc_b_span = 96.0 * arc_b + 75.0 * gap_close
            arc_a_start = -24.0 + 5.0 * gap_close + arc_breathe + settle_wave * 2.6
            arc_b_start = 168.0 - 19.0 * gap_close - arc_breathe * 0.65 - settle_wave * 2.1
            painter.drawArc(rect, int(arc_a_start * 16), int(arc_a_span * 16))
            painter.drawArc(rect, int(arc_b_start * 16), int(arc_b_span * 16))

        lock_alpha = int(224 * lock * fade)
        if lock_alpha <= 0:
            return

        core_color = QColor(255, 247, 206, lock_alpha)
        pen = QPen(core_color, 1.6 + 0.8 * lock)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawEllipse(rect)

        residue_alpha = int(34 * math.sin(math.pi * _segment(progress, 0.70, 0.85)) * fade)
        if residue_alpha > 0:
            painter.setPen(QPen(QColor(255, 214, 90, residue_alpha), 5.5))
            painter.drawEllipse(rect.adjusted(-1.8, -1.0, 1.8, 1.0))

    def _draw_precharge_arcs(self, painter: QPainter, rect: QRectF, strength: float) -> None:
        if strength <= 0.0:
            return

        pen = QPen(QColor(179, 48, 41, int(74 * strength)), 1.0)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawArc(rect.adjusted(4.0, 2.0, -4.0, -2.0), int(38 * 16), int(24 * 16))
        painter.drawArc(rect.adjusted(4.0, 2.0, -4.0, -2.0), int(205 * 16), int(28 * 16))

        pen = QPen(QColor(255, 214, 90, int(62 * strength)), 0.9)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawArc(rect.adjusted(-3.0, -1.8, 3.0, 1.8), int(-18 * 16), int(18 * 16))
        painter.drawArc(rect.adjusted(-3.0, -1.8, 3.0, 1.8), int(152 * 16), int(16 * 16))

    def _draw_active_axis(self, painter: QPainter, strength: float, scan: float) -> None:
        if strength <= 0.0:
            return

        center_x = self.width() * 0.5
        top_y = self.height() * 0.16
        bottom_y = self.height() * 0.72
        red_alpha = int(98 * strength)
        gold_alpha = int(72 * strength)

        line = QLinearGradient(center_x, top_y, center_x, bottom_y)
        line.setColorAt(0.0, QColor(179, 48, 41, 0))
        line.setColorAt(0.43, QColor(179, 48, 41, red_alpha))
        line.setColorAt(0.51, QColor(255, 214, 90, gold_alpha))
        line.setColorAt(1.0, QColor(179, 48, 41, 0))
        painter.setPen(QPen(QBrush(line), 1.0))
        painter.drawLine(QPointF(center_x, top_y), QPointF(center_x, bottom_y))

        core = QLinearGradient(center_x - 34.0, self.height() * 0.43, center_x + 34.0, self.height() * 0.43)
        core.setColorAt(0.0, QColor(255, 214, 90, 0))
        core.setColorAt(0.5, QColor(255, 214, 90, int(54 * strength)))
        core.setColorAt(1.0, QColor(255, 214, 90, 0))
        painter.setPen(QPen(QBrush(core), 0.8))
        painter.drawLine(QPointF(center_x - 34.0, self.height() * 0.43), QPointF(center_x + 34.0, self.height() * 0.43))

        if scan <= 0.0 or scan >= 1.0:
            return

        scan_y = top_y + (self.height() * 0.43 - top_y) * scan
        scan_alpha = int(82 * strength * math.sin(math.pi * scan))
        if scan_alpha <= 0:
            return

        scan_line = QLinearGradient(center_x - 42.0, scan_y, center_x + 42.0, scan_y)
        scan_line.setColorAt(0.0, QColor(255, 214, 90, 0))
        scan_line.setColorAt(0.5, QColor(255, 214, 90, scan_alpha))
        scan_line.setColorAt(1.0, QColor(255, 214, 90, 0))
        painter.setPen(QPen(QBrush(scan_line), 1.0))
        painter.drawLine(QPointF(center_x - 42.0, scan_y), QPointF(center_x + 42.0, scan_y))


class _RitualFactionRail(QWidget):
    changed = pyqtSignal()

    def __init__(self, selected: tuple[Faction, ...]) -> None:
        super().__init__()
        self._buttons: list[tuple[_RitualFactionButton, Faction]] = []

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        selected_set = set(selected)
        for faction in Faction:
            button = _RitualFactionButton(faction)
            button.setChecked(faction in selected_set)
            button.toggled.connect(self._emit_changed)
            self._buttons.append((button, faction))
            layout.addWidget(button)

    def factions(self) -> tuple[Faction, ...]:
        return tuple(faction for button, faction in self._buttons if button.isChecked())

    def has_selection(self) -> bool:
        return any(button.isChecked() for button, _faction in self._buttons)

    def _emit_changed(self, _checked: bool) -> None:
        self.changed.emit()


class _RitualFactionButton(QAbstractButton):
    def __init__(self, faction: Faction) -> None:
        super().__init__()
        self._faction = faction
        self._accent = QColor(*hex_to_rgb(FACTION_ACCENTS[faction]))
        self._symbol = QSvgRenderer(str(faction_symbol_path(faction)))
        self._symbol_opacity = 0.0
        self._symbol_animation = QVariantAnimation(self)
        self._symbol_animation.setDuration(240)
        self._symbol_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._symbol_animation.valueChanged.connect(self._set_symbol_opacity)
        self.setText(faction.value)
        self.setCheckable(True)
        self.toggled.connect(self._animate_symbol)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(74, 40)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def sizeHint(self) -> QSize:
        return QSize(74, 40)

    def enterEvent(self, event: QEnterEvent) -> None:
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        path = _cut_corner_path(rect, 9.0)
        hovered = self.underMouse()
        checked = self.isChecked()
        pressed = self.isDown()

        base_alpha = 62 if checked else 20
        if hovered:
            base_alpha += 18
        if pressed:
            base_alpha += 16

        base = QLinearGradient(rect.topLeft(), rect.bottomRight())
        base.setColorAt(0.0, _with_alpha(self._accent, 34 if checked else 18))
        base.setColorAt(0.45, QColor(3, 5, 8, base_alpha))
        base.setColorAt(1.0, QColor(0, 1, 3, min(base_alpha + 34, 140)))
        painter.fillPath(path, QBrush(base))

        self._draw_symbol_background(painter, rect, path, checked, hovered, pressed)

        edge_alpha = 205 if checked else 92
        if hovered:
            edge_alpha = min(edge_alpha + 40, 255)
        painter.setPen(QPen(_with_alpha(self._accent, edge_alpha), 1.45 if checked else 0.9))
        painter.drawPath(path)

        if checked:
            inner = QRectF(rect.left() + 4, rect.top() + 4, rect.width() - 8, rect.height() - 8)
            wash = QLinearGradient(inner.left(), inner.center().y(), inner.right(), inner.center().y())
            wash.setColorAt(0.0, _with_alpha(self._accent, 0))
            wash.setColorAt(0.5, _with_alpha(self._accent, 32))
            wash.setColorAt(1.0, _with_alpha(self._accent, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(wash))
            painter.drawRect(inner)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(_with_alpha(self._accent, 58), 5.0))
            painter.drawPath(path)

        painter.setFont(ritual_font(14))
        text_color = _with_alpha(self._accent.lighter(136) if checked else self._accent, 255 if checked else 210)
        text_retreat = int(round(10 * self._symbol_opacity))
        text_rect = QRect(int(rect.left()), int(rect.top() + 1), int(rect.width() - text_retreat), int(rect.height() - 3))
        if checked:
            glow_color = _with_alpha(self._accent.lighter(122), 128)
            painter.setPen(glow_color)
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                painter.drawText(text_rect.translated(dx, dy), Qt.AlignmentFlag.AlignCenter, self.text())
            painter.setPen(_with_alpha(self._accent, 72))
            for dx, dy in ((-2, 0), (2, 0)):
                painter.drawText(text_rect.translated(dx, dy), Qt.AlignmentFlag.AlignCenter, self.text())
        painter.setPen(text_color)
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignCenter, self.text())

    def _draw_symbol_background(
        self,
        painter: QPainter,
        rect: QRectF,
        clip_path: QPainterPath,
        checked: bool,
        hovered: bool,
        pressed: bool,
    ) -> None:
        if not self._symbol.isValid() or self._symbol_opacity <= 0.01:
            return

        alpha = self._symbol_opacity * (0.52 + (0.04 if checked and hovered else 0.0) + (0.04 if checked and pressed else 0.0))
        size = min(rect.width() * 0.48, rect.height() * 0.78)
        symbol_rect = QRectF(
            rect.right() - size - 5.0,
            rect.center().y() - size * 0.5,
            size,
            size,
        )

        painter.save()
        painter.setClipPath(clip_path)
        if checked and self._symbol_opacity > 0.72:
            painter.setOpacity((self._symbol_opacity - 0.72) * 0.45)
            self._symbol.render(painter, symbol_rect.adjusted(-1.4, -1.4, 1.4, 1.4))
        painter.setOpacity(alpha)
        self._symbol.render(painter, symbol_rect)
        painter.restore()

    def _animate_symbol(self, checked: bool) -> None:
        self._symbol_animation.stop()
        self._symbol_animation.setStartValue(self._symbol_opacity)
        self._symbol_animation.setEndValue(1.0 if checked else 0.0)
        self._symbol_animation.start()

    def _set_symbol_opacity(self, value: object) -> None:
        self._symbol_opacity = max(0.0, min(float(value), 1.0))
        self.update()

class _RitualTitle(QLabel):
    def __init__(self, text: str) -> None:
        super().__init__(text)
        self.setObjectName("ritualTitle")
        self.setFixedSize(300, 70)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        
        self._clock = QElapsedTimer()
        self._clock.start()
        
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self.update)
        self._timer.start()

    def sizeHint(self) -> QSize:
        return QSize(300, 70)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(
            QPainter.RenderHint.Antialiasing | 
            QPainter.RenderHint.TextAntialiasing
        )

        w, h = self.width(), self.height()
        time = self._clock.elapsed() / 1000.0
        
        pulse = (math.sin(time * 1.5) + 1.0) * 0.5
        glow_opacity = 40 + int(30 * pulse)
        scale_factor = 1.0 + (0.01 * pulse)

        glow_grad = QRadialGradient(w/2, h/2, w/2)
        glow_grad.setColorAt(0, QColor(179, 48, 41, glow_opacity))
        glow_grad.setColorAt(0.8, QColor(179, 48, 41, 0))
        painter.fillRect(self.rect(), glow_grad)

        line_alpha = 70 + int(30 * pulse)
        
        line_grad = QLinearGradient(0, 0, w, 0)
        line_grad.setColorAt(0, Qt.GlobalColor.transparent)
        line_grad.setColorAt(0.5, QColor(179, 48, 41, line_alpha))
        line_grad.setColorAt(1, Qt.GlobalColor.transparent)
        
        painter.setPen(QPen(line_grad, 1.0))
        painter.drawLine(QPointF(40, 10), QPointF(w-40, 10))
        painter.drawLine(QPointF(40, h-10), QPointF(w-40, h-10))

        font = ritual_font(35)

        font.setCapitalization(QFont.Capitalization.AllUppercase)
        painter.setFont(font)
        
        metrics = QFontMetricsF(font)
        text_rect = metrics.boundingRect(self.text())
        
        path = QPainterPath()
        x = (w - text_rect.width()) / 2
        y = (h + metrics.ascent() - metrics.descent()) / 2
        path.addText(x, y, font, self.text())

        painter.save()
        painter.translate(w/2, h/2)
        painter.scale(scale_factor, scale_factor)
        painter.translate(-w/2, -h/2)
        
        painter.fillPath(path, QColor(255, 241, 184, 255))
        
        painter.setPen(QPen(QColor(179, 48, 41, 100), 0.5))
        painter.drawPath(path)
        painter.restore()

        painter.setPen(QColor(0, 0, 0, 30))
        for i in range(0, h, 3):
            painter.drawLine(0, i, w, i)


class _RitualActionButton(QAbstractButton):
    def __init__(self, text: str, kind: str) -> None:
        super().__init__()
        self._kind = kind
        self.setText(text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(78 if kind == "retreat" else 82, 28)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def sizeHint(self) -> QSize:
        return QSize(78 if self._kind == "retreat" else 82, 28)

    def enterEvent(self, event: QEnterEvent) -> None:
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setFont(ui_font(12, weight=QFont.Weight.DemiBold))

        rect = QRectF(self.rect()).adjusted(1, 2, -1, -2)
        hovered = self.underMouse()
        pressed = self.isDown()
        if self._kind == "retreat":
            self._draw_retreat(painter, rect, hovered, pressed)
            return

        self._draw_acceptance(painter, rect, hovered, pressed)

    def _draw_retreat(self, painter: QPainter, rect: QRectF, hovered: bool, pressed: bool) -> None:
        cued = hovered or pressed
        alpha = 158 + (88 if hovered else 0) + (36 if pressed else 0)
        line_alpha = 54 + (150 if hovered else 0) + (54 if pressed else 0)
        text_rgb = (255, 226, 194) if pressed else ((224, 218, 202) if hovered else (190, 184, 166))
        text = QColor(*text_rgb, max(96, min(alpha, 232)))

        if cued:
            retreat_wash = QLinearGradient(rect.right(), rect.center().y(), rect.left(), rect.center().y())
            retreat_wash.setColorAt(0.0, QColor(190, 184, 166, 0))
            retreat_wash.setColorAt(0.43, QColor(128, 34, 29, 82 if pressed else 0))
            retreat_wash.setColorAt(0.58, QColor(190, 184, 166, 30 if not pressed else 72))
            retreat_wash.setColorAt(1.0, QColor(190, 184, 166, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(retreat_wash))
            painter.drawRect(rect.adjusted(2, 3, -2, -3))

        y = rect.center().y()
        if cued:
            arrow_alpha = min(255, line_alpha)
            painter.setPen(QPen(QColor(255, 222, 190, arrow_alpha) if pressed else QColor(190, 184, 166, arrow_alpha), 1.7 if pressed else 1.2))
            painter.drawLine(QPointF(rect.left() + 2, y), QPointF(rect.left() + 17, y))
            painter.drawLine(QPointF(rect.left() + 2, y), QPointF(rect.left() + 8, y - 5))
            painter.drawLine(QPointF(rect.left() + 2, y), QPointF(rect.left() + 8, y + 5))
            painter.setPen(QPen(QColor(179, 48, 41, max(82, arrow_alpha - 38)) if pressed else QColor(190, 184, 166, max(42, arrow_alpha - 72)), 1.25 if pressed else 1.0))
            painter.drawLine(QPointF(rect.left() + 20, y), QPointF(rect.left() + 29, y))

        baseline = QColor(179, 48, 41, max(70, line_alpha - 34)) if pressed else QColor(190, 184, 166, max(32, line_alpha - 24))
        painter.setPen(QPen(baseline, 1.35 if pressed else 1.0))
        painter.drawLine(QPointF(rect.left() + (14 if pressed else 20), rect.bottom() - 2), QPointF(rect.right() - 6, rect.bottom() - 2))

        painter.setPen(text)
        painter.drawText(rect.adjusted(18 if cued else 10, 1 if pressed else 0, -2, -1), Qt.AlignmentFlag.AlignCenter, self.text())

    def _draw_acceptance(self, painter: QPainter, rect: QRectF, hovered: bool, pressed: bool) -> None:
        enabled = self.isEnabled()
        base_alpha = 20 + (16 if hovered else 0) + (18 if pressed and enabled else 0)
        line_alpha = 255 if pressed and enabled else 176 + (48 if hovered else 0)
        text_alpha = 255 if pressed and enabled else (236 if enabled else 96)
        if not enabled:
            base_alpha = 0
            line_alpha = 46

        glow = QLinearGradient(rect.left(), rect.center().y(), rect.right(), rect.center().y())
        glow.setColorAt(0.0, QColor(255, 214, 90, 0))
        glow.setColorAt(0.42, QColor(255, 214, 90, 0))
        glow.setColorAt(0.5, QColor(255, 214, 90, base_alpha))
        glow.setColorAt(0.58, QColor(255, 241, 184, 0))
        glow.setColorAt(1.0, QColor(255, 214, 90, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(glow))
        painter.drawRect(rect.adjusted(3, 2, -3, -3))

        accent = QColor(255, 214, 90, line_alpha)
        line_width = 1.8 if pressed and enabled else 1.1
        painter.setPen(QPen(accent, line_width))
        line_inset = 4
        painter.drawLine(QPointF(rect.left() + line_inset, rect.top() + 4), QPointF(rect.right() - line_inset, rect.top() + 4))
        painter.setPen(QPen(accent, line_width))
        painter.drawLine(QPointF(rect.left() + line_inset, rect.bottom() - 2), QPointF(rect.right() - line_inset, rect.bottom() - 2))
        painter.setPen(QPen(QColor(255, 241, 184, 184 if pressed and enabled else max(56, line_alpha - 70)), 1.25 if pressed and enabled else 1.0))
        painter.drawLine(QPointF(rect.left() + 4, rect.top() + 6), QPointF(rect.left() + 4, rect.bottom() - 6))
        painter.drawLine(QPointF(rect.right() - 4, rect.top() + 6), QPointF(rect.right() - 4, rect.bottom() - 6))

        if pressed and enabled:
            painter.setPen(QColor(255, 214, 90, 118))
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                painter.drawText(rect.adjusted(dx, dy + 1, dx, dy), Qt.AlignmentFlag.AlignCenter, self.text())
            painter.setPen(QColor(255, 247, 206, 255))
            painter.drawText(rect.adjusted(0, 1, 0, -1), Qt.AlignmentFlag.AlignCenter, self.text())
            return
        painter.setPen(QColor(255, 241, 184, text_alpha))
        painter.drawText(rect.adjusted(0, 1 if pressed and enabled else 0, 0, -1), Qt.AlignmentFlag.AlignCenter, self.text())


def _cut_corner_path(rect: QRectF, cut: float) -> QPainterPath:
    path = QPainterPath()
    path.moveTo(rect.left() + cut, rect.top())
    path.lineTo(rect.right() - cut * 0.6, rect.top())
    path.lineTo(rect.right(), rect.top() + cut * 0.6)
    path.lineTo(rect.right(), rect.bottom() - cut)
    path.lineTo(rect.right() - cut, rect.bottom())
    path.lineTo(rect.left() + cut * 0.6, rect.bottom())
    path.lineTo(rect.left(), rect.bottom() - cut * 0.6)
    path.lineTo(rect.left(), rect.top() + cut)
    path.closeSubpath()
    return path


def _with_alpha(color: QColor, alpha: int) -> QColor:
    adjusted = QColor(color)
    adjusted.setAlpha(max(0, min(alpha, 255)))
    return adjusted


def _cover_source_rect(pixmap: QPixmap, bounds: QRect) -> QRect:
    source = pixmap.rect()
    if bounds.width() <= 0 or bounds.height() <= 0 or source.width() <= 0 or source.height() <= 0:
        return source

    source_ratio = source.width() / source.height()
    target_ratio = bounds.width() / bounds.height()

    if source_ratio > target_ratio:
        width = int(source.height() * target_ratio)
        x = source.x() + (source.width() - width) // 2
        return QRect(x, source.y(), width, source.height())

    height = int(source.width() / target_ratio)
    y = source.y() + (source.height() - height) // 2
    return QRect(source.x(), y, source.width(), height)


def _segment(progress: float, start: float, end: float) -> float:
    if progress <= start:
        return 0.0
    if progress >= end:
        return 1.0
    return (progress - start) / (end - start)


def _ease_out_cubic(value: float) -> float:
    return 1.0 - pow(1.0 - value, 3)


def _ease_in_out_sine(value: float) -> float:
    return 0.5 - 0.5 * math.cos(math.pi * value)


def _ease_out_quart(value: float) -> float:
    return 1.0 - pow(1.0 - value, 4)


def _sine_pulse(value: float) -> float:
    if value <= 0.0 or value >= 1.0:
        return 0.0
    return math.sin(math.pi * value)
