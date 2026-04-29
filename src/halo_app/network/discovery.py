from __future__ import annotations

import socket
from collections.abc import Callable
from dataclasses import dataclass

from zeroconf import IPVersion, ServiceBrowser, ServiceInfo, ServiceStateChange, Zeroconf

from halo_app.core.models import Faction, factions_overlap, format_factions, normalize_factions


SERVICE_TYPE = "_halo-signal._tcp.local."


@dataclass(frozen=True)
class DiscoveredPeer:
    name: str
    host: str
    port: int
    halo_id: str
    factions: tuple[Faction, ...]


class DiscoveryService:
    def __init__(
        self,
        service_name: str,
        halo_id: str,
        factions: tuple[Faction, ...],
        port: int,
        on_peer: Callable[[DiscoveredPeer], None],
    ) -> None:
        self.service_name = _safe_service_name(service_name)
        self.halo_id = halo_id
        self.factions = normalize_factions(factions)
        self.port = port
        self._on_peer = on_peer
        self._zeroconf: Zeroconf | None = None
        self._browser: ServiceBrowser | None = None
        self._info: ServiceInfo | None = None

    def start(self) -> None:
        self._zeroconf = Zeroconf(ip_version=IPVersion.V4Only)
        self._info = ServiceInfo(
            SERVICE_TYPE,
            f"{self.service_name}.{SERVICE_TYPE}",
            addresses=[socket.inet_aton(_local_ipv4())],
            port=self.port,
            properties={
                "halo_id": self.halo_id,
                "factions": format_factions(self.factions),
                "app": "halo",
            },
            server=f"{self.service_name}.local.",
        )
        self._zeroconf.register_service(self._info)
        self._browser = ServiceBrowser(self._zeroconf, SERVICE_TYPE, handlers=[self._on_service_state_change])

    def stop(self) -> None:
        if self._zeroconf is None:
            return
        if self._info is not None:
            self._zeroconf.unregister_service(self._info)
        self._zeroconf.close()
        self._browser = None
        self._info = None
        self._zeroconf = None

    def _on_service_state_change(
        self,
        zeroconf: Zeroconf,
        service_type: str,
        name: str,
        state_change: ServiceStateChange,
    ) -> None:
        try:
            if state_change is not ServiceStateChange.Added:
                return

            info = zeroconf.get_service_info(service_type, name, timeout=1000)
            if info is None:
                return

            properties = {key.decode("utf-8"): value.decode("utf-8") for key, value in info.properties.items()}
            halo_id = properties.get("halo_id", "")
            if not halo_id or halo_id == self.halo_id:
                return

            factions = _parse_factions(properties.get("factions", ""))
            if not factions_overlap(factions, self.factions):
                return

            addresses = info.parsed_scoped_addresses(IPVersion.V4Only)
            if not addresses:
                return

            self._on_peer(
                DiscoveredPeer(
                    name=name,
                    host=addresses[0],
                    port=info.port,
                    halo_id=halo_id,
                    factions=factions,
                )
            )
        except Exception:
            return


def _safe_service_name(value: str) -> str:
    cleaned = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in value)
    return cleaned[:40] or "halo"


def _local_ipv4() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("8.8.8.8", 80))
            return probe.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def _parse_factions(value: str) -> tuple[Faction, ...]:
    items = tuple(Faction(item.strip()) for item in value.split(",") if item.strip())
    return normalize_factions(items)
