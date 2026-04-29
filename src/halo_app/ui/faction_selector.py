from __future__ import annotations

from PyQt6.QtCore import QEvent, QPointF, QRect, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QEnterEvent,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
)
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import QAbstractButton, QGridLayout, QSizePolicy, QWidget

from halo_app.core.models import Faction
from halo_app.ui.painting import cut_corner_path, with_alpha
from halo_app.ui.theme import FACTION_ACCENTS, faction_symbol_path, hex_to_rgb, ritual_font


class FactionSelector(QWidget):
    changed = pyqtSignal()

    def __init__(self, selected: tuple[Faction, ...]) -> None:
        super().__init__()
        self._buttons: list[tuple[_FactionButton, Faction]] = []

        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setHorizontalSpacing(12)
        layout.setVerticalSpacing(12)

        selected_set = set(selected)
        for index, faction in enumerate(Faction):
            button = _FactionButton(faction)
            button.setChecked(faction in selected_set)
            button.toggled.connect(self._emit_changed)
            self._buttons.append((button, faction))
            layout.addWidget(button, index // 2, index % 2)

    def factions(self) -> tuple[Faction, ...]:
        return tuple(faction for button, faction in self._buttons if button.isChecked())

    def has_selection(self) -> bool:
        return any(button.isChecked() for button, _faction in self._buttons)

    def _emit_changed(self, _checked: bool) -> None:
        self.changed.emit()


class _FactionButton(QAbstractButton):
    def __init__(self, faction: Faction) -> None:
        super().__init__()
        self._faction = faction
        self._accent = QColor(*hex_to_rgb(FACTION_ACCENTS[faction]))
        self._symbol = QSvgRenderer(str(faction_symbol_path(faction)))
        self.setText(faction.value)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumSize(156, 64)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def sizeHint(self) -> QSize:
        return QSize(176, 68)

    def enterEvent(self, event: QEnterEvent) -> None:
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        rect = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        path = cut_corner_path(rect, 13.0)
        hovered = self.underMouse()
        checked = self.isChecked()
        pressed = self.isDown()

        base_alpha = 72 if checked else 28
        if hovered:
            base_alpha += 18
        if pressed:
            base_alpha += 14

        base = QLinearGradient(rect.topLeft(), rect.bottomRight())
        base.setColorAt(0.0, with_alpha(self._accent, 28 if checked else 8))
        base.setColorAt(0.34, QColor(4, 6, 9, base_alpha))
        base.setColorAt(1.0, QColor(1, 2, 4, min(base_alpha + 34, 150)))
        painter.fillPath(path, QBrush(base))

        self._draw_symbol_background(painter, rect, path, checked, hovered, pressed)

        edge_alpha = 220 if checked else 54
        if hovered:
            edge_alpha = min(edge_alpha + 38, 255)
        painter.setPen(QPen(with_alpha(self._accent, edge_alpha), 1.4 if checked else 1.0))
        painter.drawPath(path)

        self._draw_resonance_surface(painter, rect, checked, hovered)
        self._draw_name(painter, rect, checked)

    def _draw_symbol_background(
        self,
        painter: QPainter,
        rect: QRectF,
        clip_path: QPainterPath,
        checked: bool,
        hovered: bool,
        pressed: bool,
    ) -> None:
        if not self._symbol.isValid():
            return

        alpha = 0.36 + (0.13 if checked else 0.0) + (0.05 if hovered else 0.0) + (0.04 if pressed else 0.0)
        size = min(rect.height() - 3.0, 64.0)
        symbol_rect = QRectF(
            round(rect.right() - size - 7),
            round(rect.center().y() - size * 0.5),
            size,
            size,
        )

        painter.save()
        painter.setClipPath(clip_path)
        if checked:
            painter.setOpacity(0.18)
            self._symbol.render(painter, symbol_rect.adjusted(-1.5, -1.5, 1.5, 1.5))
        painter.setOpacity(alpha)
        self._symbol.render(painter, symbol_rect)
        painter.restore()

    def _draw_resonance_surface(self, painter: QPainter, rect: QRectF, checked: bool, hovered: bool) -> None:
        accent = self._accent
        side_alpha = 224 if checked else 128
        if hovered:
            side_alpha = min(side_alpha + 26, 255)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(with_alpha(accent, side_alpha)))
        painter.drawRect(QRectF(rect.left() + 5, rect.top() + 13, 2.5, rect.height() - 26))

        if not checked:
            return

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(with_alpha(accent, 54), 7.0))
        painter.drawPath(cut_corner_path(rect.adjusted(1, 1, -1, -1), 13.0))

        wash = QLinearGradient(rect.left(), rect.top(), rect.right(), rect.top())
        wash.setColorAt(0.0, with_alpha(accent, 32))
        wash.setColorAt(0.5, with_alpha(accent, 8))
        wash.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(wash))
        painter.drawRect(rect.adjusted(9, 6, -9, -6))

    def _draw_name(self, painter: QPainter, rect: QRectF, checked: bool) -> None:
        text_color = with_alpha(self._accent, 232 if checked else 214)
        painter.setFont(ritual_font(15))
        text_rect = QRect(int(rect.left() + 24), int(rect.top()), int(rect.width() - 42), int(rect.height()))
        if checked:
            painter.setPen(with_alpha(self._accent, 92))
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                painter.drawText(text_rect.translated(dx, dy), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())
            painter.setPen(with_alpha(self._accent, 42))
            for dx, dy in ((-2, 0), (2, 0)):
                painter.drawText(text_rect.translated(dx, dy), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())
        painter.setPen(text_color)
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())
