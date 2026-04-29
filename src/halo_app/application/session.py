from __future__ import annotations

import sys
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime

from halo_app.activity.monitor import ActivityMonitor
from halo_app.activity.rules import default_rules
from halo_app.application.state import HaloSessionState
from halo_app.core.config import save_identity
from halo_app.core.models import (
    DEFAULT_DISPLAY_NAME,
    Faction,
    HALO_COLORS,
    HaloSignal,
    Identity,
    Mood,
    PeerState,
    Presence,
    ResonanceLevel,
    factions_overlap,
    normalize_factions,
)
from halo_app.network.discovery import DiscoveredPeer, DiscoveryService
from halo_app.network.runtime import NetworkRuntime


SignalSink = Callable[[HaloSignal], None]
PeerSink = Callable[[DiscoveredPeer], None]


class HaloSession:
    """Owns runtime state and side effects without depending on Qt widgets."""

    def __init__(
        self,
        identity: Identity,
        *,
        signal_sink: SignalSink,
        peer_sink: PeerSink,
    ) -> None:
        self._identity = identity
        self._monitor = ActivityMonitor(default_rules())
        self._network: NetworkRuntime | None = NetworkRuntime(0, signal_sink)
        self._discovery: DiscoveryService | None = None
        self._peer_sink = peer_sink
        self._peers: dict[str, PeerState] = {}
        self._last_local_signal: HaloSignal | None = None
        self._started = False

    @property
    def identity(self) -> Identity:
        return self._identity

    def start(self) -> None:
        if self._started:
            return

        self._started = True
        self._monitor.start()
        self._start_network()

    def stop(self) -> None:
        if self._discovery is not None:
            self._discovery.stop()
            self._discovery = None
        if self._network is not None:
            self._network.stop()
        self._monitor.stop()
        self._started = False

    def refresh(self) -> HaloSessionState:
        local_signal = _shared_signal(
            HaloSignal.from_activity(self._identity, self._monitor.snapshot(), self._identity.factions)
        )
        self._last_local_signal = local_signal
        self._remove_expired_peers()
        if self._network is not None and self._identity.resonance_level is not ResonanceLevel.SILENT:
            self._network.emit_signal(local_signal)
        return self.state()

    def receive_signal(self, value: object) -> HaloSessionState | None:
        if not isinstance(value, HaloSignal):
            return None
        if self._identity.resonance_level is ResonanceLevel.SILENT:
            return None
        if value.halo_id == self._identity.halo_id:
            return None
        if not factions_overlap(value.factions, self._identity.factions):
            return None

        self._peers[value.halo_id] = PeerState(signal=value, last_seen_at=datetime.now(UTC))
        return self.state()

    def add_discovered_peer(self, value: object) -> None:
        if not isinstance(value, DiscoveredPeer) or self._network is None:
            return
        if self._identity.resonance_level is ResonanceLevel.SILENT:
            return
        self._network.add_peer(value.host, value.port)

    def update_identity(
        self,
        name: str,
        factions: tuple[Faction, ...],
        resonance_level: ResonanceLevel,
        reduced_motion: bool,
    ) -> HaloSessionState:
        updated = Identity(
            halo_id=self._identity.halo_id,
            name=name.strip() or DEFAULT_DISPLAY_NAME,
            factions=normalize_factions(factions),
            resonance_level=resonance_level,
            reduced_motion=reduced_motion,
        )
        save_identity(updated)
        self._identity = updated
        self._peers.clear()
        if self._network is not None:
            self._network.clear_peers()
        self._restart_discovery()
        return self.refresh()

    def state(self) -> HaloSessionState:
        self._remove_expired_peers()
        return HaloSessionState(
            identity=self._identity,
            local_signal=self._last_local_signal,
            peer_signals=tuple(state.display_signal() for state in self._peers.values()),
        )

    def _start_network(self) -> None:
        if self._network is None:
            return

        network = self._network
        try:
            network.start()
            self._start_discovery()
        except Exception as exc:
            print(f"failed to start network runtime: {exc}", file=sys.stderr, flush=True)
            try:
                network.stop()
            except Exception:
                pass
            self._network = None

    def _start_discovery(self) -> None:
        if self._network is None:
            return
        if self._identity.resonance_level is ResonanceLevel.SILENT:
            return

        bound_port = self._network.bound_port
        self._discovery = DiscoveryService(
            service_name=f"{self._identity.name}-{bound_port}",
            halo_id=self._identity.halo_id,
            factions=self._identity.factions,
            port=bound_port,
            on_peer=self._peer_sink,
        )
        self._discovery.start()

    def _restart_discovery(self) -> None:
        if self._discovery is not None:
            self._discovery.stop()
            self._discovery = None
        self._start_discovery()

    def _remove_expired_peers(self) -> None:
        expired_ids = [halo_id for halo_id, state in self._peers.items() if state.is_expired]
        for halo_id in expired_ids:
            del self._peers[halo_id]


def _shared_signal(signal: HaloSignal) -> HaloSignal:
    if signal.resonance_level is ResonanceLevel.PUBLIC:
        return signal

    if signal.resonance_level is ResonanceLevel.LIMITED:
        presence = _coarse_presence(signal.presence)
        return replace(
            signal,
            presence=presence,
            activity=PRESENCE_LABEL_ACTIVITY[presence],
            detail="",
            halo_color="#A9A9A9",
            mood=Mood.AWAY if presence is Presence.AWAY else Mood.RELAXED,
        )

    return replace(
        signal,
        presence=Presence.SILENT,
        activity="침묵",
        detail="",
        halo_color=HALO_COLORS[Mood.AWAY],
        mood=Mood.AWAY,
    )


PRESENCE_LABEL_ACTIVITY: dict[Presence, str] = {
    Presence.ONLINE: "온라인",
    Presence.IDLE: "온라인",
    Presence.AWAY: "자리비움",
    Presence.SILENT: "침묵",
    Presence.OFFLINE: "오프라인",
}


def _coarse_presence(presence: Presence) -> Presence:
    if presence in (Presence.AWAY, Presence.OFFLINE, Presence.SILENT):
        return presence
    return Presence.ONLINE
