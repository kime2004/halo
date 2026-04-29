from __future__ import annotations

from PyQt6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QEnterEvent, QFont, QLinearGradient, QPainter, QPaintEvent, QPen
from PyQt6.QtWidgets import QAbstractButton, QHBoxLayout, QSizePolicy, QWidget

from halo_app.core.models import ResonanceLevel
from halo_app.ui.painting import cut_corner_path, with_alpha
from halo_app.ui.theme import RESONANCE_LABELS, ui_font


class ResonanceSelector(QWidget):
    changed = pyqtSignal()

    def __init__(self, selected: ResonanceLevel) -> None:
        super().__init__()
        self._selected = ResonanceLevel.PUBLIC
        self._buttons: dict[ResonanceLevel, _ResonanceButton] = {}

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        for level in ResonanceLevel:
            button = _ResonanceButton(level)
            button.clicked.connect(lambda _checked=False, value=level: self._select(value))
            self._buttons[level] = button
            layout.addWidget(button)

        self._select(selected, emit=False)

    def value(self) -> ResonanceLevel:
        return self._selected

    def _select(self, selected: ResonanceLevel, *, emit: bool = True) -> None:
        if selected not in self._buttons:
            selected = ResonanceLevel.PUBLIC

        previous = self._selected
        self._selected = selected
        for level, button in self._buttons.items():
            button.setChecked(level is selected)
            button.update()

        if emit and previous != selected:
            self.changed.emit()


class _ResonanceButton(QAbstractButton):
    _ACCENTS: dict[ResonanceLevel, str] = {
        ResonanceLevel.PUBLIC: "#FFD65A",
        ResonanceLevel.LIMITED: "#D8CFAA",
        ResonanceLevel.SILENT: "#7E8896",
    }
    _STRENGTH: dict[ResonanceLevel, int] = {
        ResonanceLevel.PUBLIC: 3,
        ResonanceLevel.LIMITED: 2,
        ResonanceLevel.SILENT: 1,
    }

    def __init__(self, level: ResonanceLevel) -> None:
        super().__init__()
        self._level = level
        self._accent = QColor(self._ACCENTS[level])
        self.setText(RESONANCE_LABELS[level])
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumSize(112, 78)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def sizeHint(self) -> QSize:
        return QSize(122, 82)

    def enterEvent(self, event: QEnterEvent) -> None:
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        checked = self.isChecked()
        hovered = self.underMouse()
        pressed = self.isDown()
        path = cut_corner_path(rect, 14.0)

        base_alpha = 210 if checked else 148
        if hovered:
            base_alpha += 24
        if pressed:
            base_alpha += 12

        fill = QLinearGradient(rect.topLeft(), rect.bottomRight())
        fill.setColorAt(0.0, with_alpha(self._accent, 30 if checked else 8))
        fill.setColorAt(0.42, QColor(14, 18, 24, min(base_alpha, 245)))
        fill.setColorAt(1.0, QColor(2, 4, 7, min(base_alpha + 18, 255)))
        painter.fillPath(path, QBrush(fill))

        if checked:
            painter.setPen(QPen(with_alpha(self._accent, 46), 7.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(cut_corner_path(rect.adjusted(2.0, 2.0, -2.0, -2.0), 12.0))

        border_alpha = 220 if checked else 62
        if hovered:
            border_alpha = min(border_alpha + 34, 255)
        painter.setPen(QPen(with_alpha(self._accent, border_alpha), 1.45 if checked else 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)

        self._draw_strength_meter(painter, rect, checked)
        self._draw_resonance_mark(painter, rect, checked, hovered)
        self._draw_label(painter, rect, checked)

    def _draw_strength_meter(self, painter: QPainter, rect: QRectF, checked: bool) -> None:
        active = self._STRENGTH[self._level]
        for index in range(3):
            dot = QRectF(rect.right() - 28.0 + index * 6.5, rect.top() + 9.0, 3.2, 12.0)
            alpha = 176 if checked and index < active else 42
            if not checked and index < active:
                alpha = 88
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(with_alpha(self._accent, alpha)))
            painter.drawRoundedRect(dot, 1.6, 1.6)

    def _draw_resonance_mark(self, painter: QPainter, rect: QRectF, checked: bool, hovered: bool) -> None:
        center = QPointF(rect.left() + 34.0, rect.top() + 31.0)
        ring = QRectF(center.x() - 13.5, center.y() - 13.5, 27.0, 27.0)
        alpha = 218 if checked else 118
        if hovered:
            alpha = min(alpha + 34, 255)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(with_alpha(self._accent, alpha), 1.6))

        if self._level is ResonanceLevel.PUBLIC:
            painter.drawEllipse(ring)
            painter.setPen(QPen(with_alpha(self._accent, 148 if checked else 72), 1.0))
            painter.drawEllipse(ring.adjusted(5.5, 5.5, -5.5, -5.5))
            painter.drawArc(ring.adjusted(-8.0, -6.0, 8.0, 6.0), 35 * 16, 110 * 16)
            painter.drawArc(ring.adjusted(-8.0, -6.0, 8.0, 6.0), 215 * 16, 110 * 16)
            return

        if self._level is ResonanceLevel.LIMITED:
            painter.drawArc(ring, 35 * 16, 110 * 16)
            painter.drawArc(ring, 215 * 16, 110 * 16)
            painter.setPen(QPen(with_alpha(self._accent, 188 if checked else 96), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(QPointF(center.x() - 5.2, center.y() - 9.0), QPointF(center.x() - 5.2, center.y() + 9.0))
            painter.drawLine(QPointF(center.x() + 5.2, center.y() - 9.0), QPointF(center.x() + 5.2, center.y() + 9.0))
            return

        painter.drawEllipse(ring.adjusted(2.0, 2.0, -2.0, -2.0))
        painter.setPen(QPen(with_alpha(self._accent, 190 if checked else 104), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(QPointF(center.x() - 9.5, center.y() + 9.5), QPointF(center.x() + 9.5, center.y() - 9.5))
        painter.setPen(QPen(with_alpha(self._accent, 56 if checked else 28), 6.0))
        painter.drawEllipse(ring.adjusted(2.0, 2.0, -2.0, -2.0))

    def _draw_label(self, painter: QPainter, rect: QRectF, checked: bool) -> None:
        painter.setFont(ui_font(13, weight=QFont.Weight.DemiBold))
        painter.setPen(QColor("#FFF1B8" if checked else "#C6BFAE"))
        painter.drawText(
            rect.adjusted(13.0, 36.0, -13.0, -7.0),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            self.text(),
        )
