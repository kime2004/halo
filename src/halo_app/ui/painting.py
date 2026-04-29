from __future__ import annotations

from PyQt6.QtCore import QRectF
from PyQt6.QtGui import QColor, QPainterPath


def cut_corner_path(rect: QRectF, cut: float) -> QPainterPath:
    path = QPainterPath()
    path.moveTo(rect.left() + cut, rect.top())
    path.lineTo(rect.right() - cut * 0.55, rect.top())
    path.lineTo(rect.right(), rect.top() + cut * 0.55)
    path.lineTo(rect.right(), rect.bottom() - cut)
    path.lineTo(rect.right() - cut, rect.bottom())
    path.lineTo(rect.left() + cut * 0.55, rect.bottom())
    path.lineTo(rect.left(), rect.bottom() - cut * 0.55)
    path.lineTo(rect.left(), rect.top() + cut)
    path.closeSubpath()
    return path


def with_alpha(color: QColor, alpha: int) -> QColor:
    adjusted = QColor(color)
    adjusted.setAlpha(max(0, min(alpha, 255)))
    return adjusted
