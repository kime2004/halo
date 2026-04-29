from __future__ import annotations

import atexit
import faulthandler
import signal as os_signal
import sys
import threading
import traceback as traceback_module
from typing import TextIO

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

from halo_app.application.session import HaloSession
from halo_app.core.config import config_dir, create_identity, load_identity
from halo_app.core.models import Identity
from halo_app.core.single_instance import SingleInstanceLock
from halo_app.ui.icons import app_icon
from halo_app.ui.qt_bridge import QtSignalBridge
from halo_app.ui.shell import DesktopShell, IdentityDraft
from halo_app.ui.theme import load_app_fonts, ui_font
from halo_app.ui.windowing import configure_qt_environment


_DIAGNOSTIC_STREAM: TextIO | None = None
_DIAGNOSTICS_CLOSE_REGISTERED = False


class HaloApp:
    def __init__(self, argv: list[str]) -> None:
        _install_diagnostics()
        configure_qt_environment()

        self.qt = QApplication(argv)
        self.qt.setWindowIcon(app_icon())
        load_app_fonts()
        self.qt.setFont(ui_font(12))
        self.qt.setQuitOnLastWindowClosed(False)
        os_signal.signal(os_signal.SIGINT, lambda *_args: self.qt.quit())

        self.shell = DesktopShell(self.qt, on_settings_requested=self._open_settings)
        self._bridge = QtSignalBridge(on_signal=self._receive_signal, on_peer=self._on_discovered_peer)
        self.session = HaloSession(
            self._load_identity(),
            signal_sink=self._bridge.signal_received.emit,
            peer_sink=self._bridge.peer_discovered.emit,
        )
        self.qt.aboutToQuit.connect(self.session.stop)

        self.session.start()
        self.shell.show()

        self._refresh_timer = QTimer()
        self._refresh_timer.timeout.connect(self._refresh)
        self._refresh_timer.start(2000)

        self._interrupt_timer = QTimer()
        self._interrupt_timer.timeout.connect(lambda: None)
        self._interrupt_timer.start(100)
        self._refresh()

    def run(self) -> int:
        return self.qt.exec()

    def _refresh(self) -> None:
        self.shell.render(self.session.refresh())

    def _receive_signal(self, value: object) -> None:
        state = self.session.receive_signal(value)
        if state is not None:
            self.shell.render(state)

    def _on_discovered_peer(self, value: object) -> None:
        self.session.add_discovered_peer(value)

    def _open_settings(self) -> None:
        self.shell.show_settings(self.session.identity, self._apply_settings)

    def _apply_settings(self, draft: IdentityDraft) -> None:
        self.shell.render(
            self.session.update_identity(
                draft.name,
                draft.factions,
                draft.resonance_level,
                draft.reduced_motion,
            )
        )

    def _load_identity(self) -> Identity:
        identity = load_identity()
        if identity is not None:
            return identity

        draft = self.shell.request_onboarding()
        if draft is None:
            raise SystemExit(1)
        return _create_identity(draft)


def main() -> int:
    instance_lock = SingleInstanceLock()
    if not instance_lock.acquire():
        return 0

    try:
        app = HaloApp(argv=[sys.argv[0]])
        app.qt.aboutToQuit.connect(instance_lock.release)
        return app.run()
    finally:
        instance_lock.release()


def _create_identity(draft: IdentityDraft) -> Identity:
    return create_identity(draft.name, draft.factions, draft.resonance_level, draft.reduced_motion)


def _install_diagnostics() -> None:
    stream = _diagnostic_stream()
    try:
        if stream is not None:
            faulthandler.enable(file=stream, all_threads=True)
        else:
            faulthandler.enable()
    except (RuntimeError, OSError, ValueError):
        # Windowed/frozen launches can have no usable stderr. Diagnostics are best effort.
        pass

    def excepthook(exc_type, exc_value, exc_traceback):
        _write_unhandled_exception("unhandled exception:", exc_type, exc_value, exc_traceback)

    def thread_excepthook(args):
        _write_unhandled_exception(
            f"unhandled thread exception in {args.thread.name}:",
            args.exc_type,
            args.exc_value,
            args.exc_traceback,
        )

    sys.excepthook = excepthook
    threading.excepthook = thread_excepthook


def _diagnostic_stream() -> TextIO | None:
    global _DIAGNOSTIC_STREAM, _DIAGNOSTICS_CLOSE_REGISTERED

    if sys.stderr is not None:
        return sys.stderr
    if _DIAGNOSTIC_STREAM is not None:
        return _DIAGNOSTIC_STREAM

    try:
        path = config_dir() / "halo.log"
        path.parent.mkdir(parents=True, exist_ok=True)
        _DIAGNOSTIC_STREAM = path.open("a", encoding="utf-8", buffering=1)
    except OSError:
        return None

    sys.stderr = _DIAGNOSTIC_STREAM
    if sys.stdout is None:
        sys.stdout = _DIAGNOSTIC_STREAM
    if not _DIAGNOSTICS_CLOSE_REGISTERED:
        atexit.register(_close_diagnostics)
        _DIAGNOSTICS_CLOSE_REGISTERED = True
    return _DIAGNOSTIC_STREAM


def _write_unhandled_exception(label: str, exc_type: type[BaseException], exc_value: BaseException, exc_traceback: object) -> None:
    stream = _diagnostic_stream()
    if stream is None:
        return

    print(label, file=stream, flush=True)
    traceback_module.print_exception(exc_type, exc_value, exc_traceback, file=stream)
    stream.flush()


def _close_diagnostics() -> None:
    global _DIAGNOSTIC_STREAM

    stream = _DIAGNOSTIC_STREAM
    if stream is None:
        return

    try:
        if faulthandler.is_enabled():
            faulthandler.disable()
    except Exception:
        pass

    if sys.stderr is stream:
        sys.stderr = None
    if sys.stdout is stream:
        sys.stdout = None
    try:
        stream.close()
    except OSError:
        pass
    _DIAGNOSTIC_STREAM = None
