from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot


class QtSignalBridge(QObject):
    signal_received = pyqtSignal(object)
    peer_discovered = pyqtSignal(object)

    def __init__(
        self,
        *,
        on_signal: Callable[[object], None],
        on_peer: Callable[[object], None],
    ) -> None:
        super().__init__()
        self._on_signal = on_signal
        self._on_peer = on_peer
        self.signal_received.connect(self._receive_signal)
        self.peer_discovered.connect(self._discover_peer)

    @pyqtSlot(object)
    def _receive_signal(self, value: object) -> None:
        self._on_signal(value)

    @pyqtSlot(object)
    def _discover_peer(self, value: object) -> None:
        self._on_peer(value)

