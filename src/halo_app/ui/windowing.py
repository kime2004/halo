from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import QWidget


HEADLESS_PLATFORMS = {"minimal", "offscreen"}
HALO_WINDOW_SIZE = (360, 460)
HALO_WINDOW_START = (80, 120)
ONBOARDING_WINDOW_SIZE = (720, 520)
SETTINGS_MIN_WIDTH = 420


def configure_qt_environment() -> None:
    if sys.platform != "win32":
        return
    if not _is_headless_platform():
        return
    if os.getenv("QT_QPA_FONTDIR"):
        return

    fonts_dir = Path(os.environ.get("WINDIR", "C:\\Windows")) / "Fonts"
    if fonts_dir.exists():
        os.environ["QT_QPA_FONTDIR"] = str(fonts_dir)


def configure_halo_window(widget: QWidget) -> None:
    widget.setWindowFlags(_halo_window_flags())
    widget.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    widget.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
    widget.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, False)
    widget.setAutoFillBackground(False)
    widget.setStyleSheet("background: transparent; border: none;")
    widget.setMouseTracking(True)
    widget.resize(*HALO_WINDOW_SIZE)


def configure_onboarding_window(widget: QWidget) -> None:
    widget.setFixedSize(*ONBOARDING_WINDOW_SIZE)


def configure_settings_window(widget: QWidget) -> None:
    widget.setMinimumWidth(SETTINGS_MIN_WIDTH)


def show_or_raise(widget: QWidget) -> None:
    widget.show()
    if supports_window_raise():
        widget.raise_()


def supports_window_raise() -> bool:
    if QGuiApplication.instance() is None:
        return True
    return QGuiApplication.platformName().lower() not in HEADLESS_PLATFORMS


def disable_windows_frame(widget: QWidget) -> None:
    if sys.platform != "win32":
        return

    try:
        hwnd = int(widget.winId())
        dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)

        # Windows 11 can draw a 1px accent border even on frameless Qt windows.
        dwmwa_window_corner_preference = 33
        dwmwcp_donotround = ctypes.c_int(1)
        dwmapi.DwmSetWindowAttribute(
            hwnd,
            dwmwa_window_corner_preference,
            ctypes.byref(dwmwcp_donotround),
            ctypes.sizeof(dwmwcp_donotround),
        )

        dwmwa_border_color = 34
        color_none = ctypes.c_int(0xFFFFFFFE)
        dwmapi.DwmSetWindowAttribute(
            hwnd,
            dwmwa_border_color,
            ctypes.byref(color_none),
            ctypes.sizeof(color_none),
        )
    except Exception:
        return


def _halo_window_flags() -> Qt.WindowType:
    flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint
    if supports_window_raise():
        flags |= Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint
    return flags


def _is_headless_platform() -> bool:
    return os.getenv("QT_QPA_PLATFORM", "").split(":", 1)[0].lower() in HEADLESS_PLATFORMS
