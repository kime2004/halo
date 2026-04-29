from __future__ import annotations

import asyncio
import sys
import threading
from collections.abc import Callable
from concurrent.futures import Future

from halo_app.core.models import HaloSignal
from halo_app.network.node import SignalNode


class NetworkRuntime:
    def __init__(self, port: int, on_signal: Callable[[HaloSignal], None]) -> None:
        self._loop = _new_network_loop()
        self._node = SignalNode(port, self._handle_signal)
        self._on_signal = on_signal
        self._thread = threading.Thread(target=self._run_loop, name="halo-network", daemon=True)
        self._futures: set[Future[object]] = set()
        self._lock = threading.Lock()
        self._started = False

    def add_peer(self, host: str, port: int) -> None:
        self._node.add_peer(host, port)

    def clear_peers(self) -> None:
        self._node.clear_peers()

    @property
    def bound_port(self) -> int:
        return self._node.bound_port

    def start(self) -> None:
        if self._started:
            return
        self._started = True
        self._thread.start()
        asyncio.run_coroutine_threadsafe(self._node.start(), self._loop).result(timeout=2)

    def stop(self) -> None:
        if not self._started:
            return

        with self._lock:
            pending = tuple(self._futures)
            self._futures.clear()
        for emit_future in pending:
            emit_future.cancel()

        future = asyncio.run_coroutine_threadsafe(self._node.stop(), self._loop)
        try:
            future.result(timeout=2)
        finally:
            self._loop.call_soon_threadsafe(self._loop.stop)
            self._thread.join(timeout=2)
        self._started = False

    def emit_signal(self, signal: HaloSignal) -> None:
        if not self._started:
            return
        future = asyncio.run_coroutine_threadsafe(self._node.emit_signal(signal), self._loop)
        with self._lock:
            self._futures.add(future)
        future.add_done_callback(self._discard_future)

    async def _handle_signal(self, signal: HaloSignal) -> None:
        self._on_signal(signal)

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_forever()
        finally:
            pending = asyncio.all_tasks(self._loop)
            for task in pending:
                task.cancel()
            if pending:
                self._loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            self._loop.close()

    def _discard_future(self, future: Future[object]) -> None:
        with self._lock:
            self._futures.discard(future)

        if future.cancelled():
            return
        future.exception()


def _new_network_loop() -> asyncio.AbstractEventLoop:
    if sys.platform == "win32":
        return asyncio.WindowsSelectorEventLoopPolicy().new_event_loop()
    return asyncio.new_event_loop()
