from __future__ import annotations

import threading
from datetime import UTC, datetime
from sys import platform

from halo_app.activity.rules import RuleSet
from halo_app.activity.windows import get_active_window
from halo_app.core.models import ActivitySnapshot, HALO_COLORS, Mood, Presence

if platform == "win32":
    import ctypes
    from ctypes import wintypes

    class LastInputInfo(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.UINT),
            ("dwTime", wintypes.DWORD),
        ]

    _USER32 = ctypes.WinDLL("user32", use_last_error=True)
    _KERNEL32 = ctypes.WinDLL("kernel32", use_last_error=True)
else:
    ctypes = None
    LastInputInfo = None
    _USER32 = None
    _KERNEL32 = None


class InputIdleTracker:
    def __init__(self) -> None:
        self._last_input_at = datetime.now(UTC)
        self._started = False
        self._uses_native_idle = platform == "win32"
        self._lock = threading.Lock()
        self._listeners: list[object] = []

    def start(self) -> None:
        if self._started:
            return
        self._started = True
        if self._uses_native_idle:
            return

        from pynput import keyboard, mouse

        def touch(*_args: object) -> None:
            self.touch()

        self._listeners = [
            keyboard.Listener(on_press=touch),
            mouse.Listener(on_move=touch, on_click=touch, on_scroll=touch),
        ]
        for listener in self._listeners:
            listener.start()

    def stop(self) -> None:
        for listener in self._listeners:
            listener.stop()
        self._listeners = []
        self._started = False

    def touch(self) -> None:
        with self._lock:
            self._last_input_at = datetime.now(UTC)

    def idle_seconds(self) -> float:
        if self._uses_native_idle:
            native_idle = _windows_idle_seconds()
            if native_idle is not None:
                return native_idle

        with self._lock:
            return (datetime.now(UTC) - self._last_input_at).total_seconds()


def _windows_idle_seconds() -> float | None:
    if platform != "win32":
        return None

    try:
        if ctypes is None or LastInputInfo is None or _USER32 is None or _KERNEL32 is None:
            return None

        info = LastInputInfo()
        info.cbSize = ctypes.sizeof(info)

        if not _USER32.GetLastInputInfo(ctypes.byref(info)):
            return None

        elapsed_ms = _KERNEL32.GetTickCount() - info.dwTime
        return max(0.0, elapsed_ms / 1000)
    except Exception:
        return None


class ActivityMonitor:
    def __init__(self, rules: RuleSet, idle_tracker: InputIdleTracker | None = None) -> None:
        self._rules = rules
        self._idle_tracker = idle_tracker or InputIdleTracker()

    def start(self) -> None:
        self._idle_tracker.start()

    def stop(self) -> None:
        self._idle_tracker.stop()

    def snapshot(self) -> ActivitySnapshot:
        idle_seconds = self._idle_tracker.idle_seconds()
        now = datetime.now(UTC)
        active = get_active_window()
        matched = self._rules.classify(active.process_name, active.title)
        app_name = self._rules.privacy.app_name_for(active.process_name, active.display_name)
        activity = _activity_label(matched.label if matched else "온라인", app_name)
        detail = self._rules.privacy.detail_for(
            active.process_name,
            active.title,
            active.display_name,
            matched.detail if matched else None,
        )

        if idle_seconds >= 15 * 60:
            return ActivitySnapshot(
                Presence.AWAY,
                "자리비움",
                _idle_detail(activity, detail, "15분 이상 입력 없음"),
                Mood.AWAY,
                HALO_COLORS[Mood.AWAY],
                now,
            )
        if idle_seconds >= 5 * 60:
            return ActivitySnapshot(
                Presence.IDLE,
                "자리비움",
                _idle_detail(activity, detail, "5분 이상 입력 없음"),
                Mood.AWAY,
                HALO_COLORS[Mood.AWAY],
                now,
            )

        if matched:
            return ActivitySnapshot(
                presence=Presence.ONLINE,
                activity=activity,
                detail=detail,
                mood=matched.mood,
                halo_color=matched.halo_color,
                observed_at=now,
            )

        return ActivitySnapshot(Presence.ONLINE, activity, detail, Mood.RELAXED, HALO_COLORS[Mood.RELAXED], now)


def _activity_label(base: str, app_name: str) -> str:
    label = base.strip() or "온라인"
    app = app_name.strip()
    if not app:
        return label
    if app.lower() in label.lower():
        return label
    return f"{label} ({app})"


def _idle_detail(activity: str, detail: str, reason: str) -> str:
    parts = []
    if activity and activity != "온라인":
        parts.append(activity)
    if detail and detail not in parts:
        parts.append(detail)
    parts.append(reason)
    return " · ".join(parts)
