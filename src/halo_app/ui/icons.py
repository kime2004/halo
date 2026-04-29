from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPixmap


_ASSET_DIR = Path(__file__).resolve().parents[1] / "assets"
APP_ICON_PNG_PATH = _ASSET_DIR / "app_icon.png"
APP_ICON_ICO_PATH = _ASSET_DIR / "app_icon.ico"


def app_icon() -> QIcon:
    return QIcon(str(APP_ICON_PNG_PATH))


def tray_icon(color: QColor | str = "#FFD700") -> QIcon:
    icon_color = QColor(color)
    if not icon_color.isValid():
        icon_color = QColor("#FFD700")
    return QIcon(_tinted_icon_pixmap(_tray_accent_color(icon_color), QSize(64, 64)))


def _tinted_icon_pixmap(color: QColor, size: QSize) -> QPixmap:
    source = QPixmap(str(APP_ICON_PNG_PATH))
    canvas = QPixmap(size)
    canvas.fill(QColor(0, 0, 0, 0))

    if source.isNull():
        return canvas

    scaled = source.scaled(size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    x = (size.width() - scaled.width()) // 2
    y = (size.height() - scaled.height()) // 2

    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    painter.drawPixmap(x, y, scaled)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(canvas.rect(), color)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
    painter.setOpacity(0.34)
    painter.drawPixmap(x, y, scaled)
    painter.end()
    return canvas


def _tray_accent_color(color: QColor) -> QColor:
    hsv = color.toHsv()
    hue = hsv.hue()
    if hue < 0:
        hue = 44

    saturation = min(255, max(155, int(hsv.saturation() * 1.7)))
    value = min(255, max(215, int(hsv.value() * 1.08)))
    return QColor.fromHsv(hue, saturation, value)
