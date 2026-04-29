from __future__ import annotations

from dataclasses import dataclass

from halo_app.core.models import Faction, HaloSignal, Identity


@dataclass(frozen=True)
class HaloSessionState:
    identity: Identity
    local_signal: HaloSignal | None
    peer_signals: tuple[HaloSignal, ...]

    @property
    def factions(self) -> tuple[Faction, ...]:
        return self.identity.factions

    @property
    def connection_count(self) -> int:
        return len(self.peer_signals)

