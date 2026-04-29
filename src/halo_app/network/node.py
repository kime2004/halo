from __future__ import annotations

import asyncio
import threading
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from halo_app.core.models import HaloSignal
from halo_app.network.signals import decode_signal, encode_signal


SignalHandler = Callable[[HaloSignal], Awaitable[None]]


@dataclass(frozen=True)
class PeerEndpoint:
    host: str
    port: int


class SignalNode:
    def __init__(self, port: int, on_signal: SignalHandler) -> None:
        self.port = port
        self.bound_port = port
        self._on_signal = on_signal
        self._server: asyncio.AbstractServer | None = None
        self._peers: set[PeerEndpoint] = set()
        self._peer_lock = threading.Lock()

    def add_peer(self, host: str, port: int) -> None:
        with self._peer_lock:
            self._peers.add(PeerEndpoint(host, port))

    def clear_peers(self) -> None:
        with self._peer_lock:
            self._peers.clear()

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._handle_client, "0.0.0.0", self.port)
        socket = self._server.sockets[0] if self._server.sockets else None
        if socket is not None:
            self.bound_port = int(socket.getsockname()[1])

    async def stop(self) -> None:
        if self._server is None:
            return
        self._server.close()
        await self._server.wait_closed()
        self._server = None

    async def emit_signal(self, signal: HaloSignal) -> None:
        with self._peer_lock:
            peers = tuple(self._peers)

        if not peers:
            return

        await asyncio.gather(
            *(self._send_signal(peer, signal) for peer in peers),
            return_exceptions=True,
        )

    async def _send_signal(self, peer: PeerEndpoint, signal: HaloSignal) -> None:
        _reader: asyncio.StreamReader
        writer: asyncio.StreamWriter
        _reader, writer = await asyncio.wait_for(asyncio.open_connection(peer.host, peer.port), timeout=1.0)
        try:
            writer.write(encode_signal(signal))
            await asyncio.wait_for(writer.drain(), timeout=1.0)
        finally:
            await _close_writer(writer)

    async def _handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            raw = await asyncio.wait_for(reader.readline(), timeout=2.0)
            if raw:
                try:
                    signal = decode_signal(raw)
                except (KeyError, TypeError, ValueError):
                    return
                await self._on_signal(signal)
        except asyncio.TimeoutError:
            return
        finally:
            await _close_writer(writer)


async def _close_writer(writer: asyncio.StreamWriter) -> None:
    writer.close()
    try:
        await writer.wait_closed()
    except (ConnectionError, OSError, RuntimeError):
        return
