from __future__ import annotations

from PyQt6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt
from PyQt6.QtGui import QBrush, QColor, QEnterEvent, QLinearGradient, QPainter, QPaintEvent, QPainterPath, QPen
from PyQt6.QtWidgets import QCheckBox, QSizePolicy

from halo_app.ui.painting import cut_corner_path, with_alpha
from halo_app.ui.theme import ui_font


class RitualCheckBox(QCheckBox):
    def __init__(self, text: str, *, accent: str = "#FFD65A") -> None:
        super().__init__(text)
        self._accent = QColor(accent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(42)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def sizeHint(self) -> QSize:
        return QSize(220, 44)

    def hitButton(self, pos: QPoint) -> bool:
        return self.rect().contains(pos)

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

        path = cut_corner_path(rect, 11.0)
        fill = QLinearGradient(rect.topLeft(), rect.bottomRight())
        fill.setColorAt(0.0, with_alpha(self._accent, 25 if checked else 7))
        fill.setColorAt(0.46, QColor(13, 17, 23, 186 if checked else 132))
        fill.setColorAt(1.0, QColor(3, 5, 8, 222 if checked else 174))
        painter.fillPath(path, QBrush(fill))

        border_alpha = 188 if checked else 52
        if hovered:
            border_alpha = min(border_alpha + 42, 255)
        if pressed:
            border_alpha = min(border_alpha + 26, 255)
        painter.setPen(QPen(with_alpha(self._accent, border_alpha), 1.25 if checked else 1.0))
        painter.drawPath(path)

        self._draw_seal(painter, rect, checked, hovered)
        self._draw_text(painter, rect, checked)

    def _draw_seal(self, painter: QPainter, rect: QRectF, checked: bool, hovered: bool) -> None:
        size = 18.0
        box = QRectF(rect.left() + 14.0, rect.center().y() - size / 2, size, size)
        diamond = QPainterPath()
        diamond.moveTo(box.center().x(), box.top())
        diamond.lineTo(box.right(), box.center().y())
        diamond.lineTo(box.center().x(), box.bottom())
        diamond.lineTo(box.left(), box.center().y())
        diamond.closeSubpath()

        painter.setPen(QPen(with_alpha(self._accent, 160 if checked else 76), 1.1))
        painter.setBrush(QBrush(with_alpha(self._accent, 44 if checked else 13)))
        painter.drawPath(diamond)

        if checked:
            painter.setPen(QPen(with_alpha(self._accent, 230), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(QPointF(box.left() + 5.0, box.center().y()), QPointF(box.center().x(), box.bottom() - 4.0))
            painter.drawLine(QPointF(box.center().x(), box.bottom() - 4.0), QPointF(box.right() - 4.0, box.top() + 4.0))
            painter.setPen(QPen(with_alpha(self._accent, 42), 5.0))
            painter.drawPath(diamond)
        elif hovered:
            painter.setPen(QPen(with_alpha(self._accent, 88), 1.2))
            painter.drawLine(QPointF(box.left() + 5.0, box.center().y()), QPointF(box.right() - 5.0, box.center().y()))

    def _draw_text(self, painter: QPainter, rect: QRectF, checked: bool) -> None:
        painter.setFont(ui_font(12))
        painter.setPen(QColor("#F3EDD8" if checked else "#BEB8A6"))
        painter.drawText(
            rect.adjusted(43.0, 0.0, -12.0, 0.0),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self.text(),
        )
