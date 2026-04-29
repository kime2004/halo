from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any


class Presence(StrEnum):
    ONLINE = "online"
    IDLE = "idle"
    AWAY = "away"
    SILENT = "silent"
    OFFLINE = "offline"


class Mood(StrEnum):
    FOCUSED = "focused"
    RELAXED = "relaxed"
    BUSY = "busy"
    AWAY = "away"
    REVEL = "revel"
    DISCONNECTED = "disconnected"


class Faction(StrEnum):
    LEX = "율법"
    NOTARY = "공증"
    PILGRIMAGE = "순례"
    REVERIE = "공상"


class ResonanceLevel(StrEnum):
    PUBLIC = "public"
    LIMITED = "limited"
    SILENT = "silent"


DEFAULT_DISPLAY_NAME = "Aurelia"
PEER_FADE_SECONDS = 10
PEER_EXPIRE_SECONDS = 12


def normalize_factions(values: Iterable[Faction]) -> tuple[Faction, ...]:
    unique: list[Faction] = []
    seen: set[Faction] = set()
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        unique.append(value)
    if not unique:
        raise ValueError("at least one faction is required")
    return tuple(unique)


def factions_overlap(left: tuple[Faction, ...], right: tuple[Faction, ...]) -> bool:
    return not set(left).isdisjoint(right)


def format_factions(values: tuple[Faction, ...]) -> str:
    return ", ".join(value.value for value in values)


HALO_COLORS: dict[Mood, str] = {
    Mood.FOCUSED: "#FFF4D6",
    Mood.RELAXED: "#FFE9B3",
    Mood.BUSY: "#FFC766",
    Mood.AWAY: "#B7D8FF",
    Mood.REVEL: "#FFC9E0",
    Mood.DISCONNECTED: "#C7B6FF",
}


@dataclass(frozen=True)
class Identity:
    halo_id: str
    name: str
    factions: tuple[Faction, ...]
    resonance_level: ResonanceLevel
    reduced_motion: bool


@dataclass(frozen=True)
class ActivitySnapshot:
    presence: Presence
    activity: str
    detail: str
    mood: Mood
    halo_color: str
    observed_at: datetime


@dataclass(frozen=True)
class HaloSignal:
    halo_id: str
    name: str
    presence: Presence
    activity: str
    detail: str
    halo_color: str
    mood: Mood
    emitted_at: datetime
    factions: tuple[Faction, ...]
    resonance_level: ResonanceLevel
    signal_type: str = "halo_signal"

    @classmethod
    def from_activity(cls, identity: Identity, activity: ActivitySnapshot, factions: tuple[Faction, ...]) -> "HaloSignal":
        return cls(
            halo_id=identity.halo_id,
            name=identity.name,
            presence=activity.presence,
            activity=activity.activity,
            detail=activity.detail,
            halo_color=activity.halo_color,
            mood=activity.mood,
            emitted_at=datetime.now(UTC),
            factions=normalize_factions(factions),
            resonance_level=identity.resonance_level,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.signal_type,
            "id": self.halo_id,
            "name": self.name,
            "presence": self.presence.value,
            "activity": self.activity,
            "detail": self.detail,
            "halo_color": self.halo_color,
            "mood": self.mood.value,
            "factions": [faction.value for faction in self.factions],
            "resonance_level": self.resonance_level.value,
            "emitted_at": self.emitted_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "HaloSignal":
        if payload.get("type") != "halo_signal":
            raise ValueError("payload is not a halo_signal")

        return cls(
            halo_id=str(payload["id"]),
            name=str(payload["name"]),
            presence=Presence(str(payload["presence"])),
            activity=str(payload.get("activity", "")),
            detail=str(payload.get("detail", "")),
            halo_color=str(payload.get("halo_color", HALO_COLORS[Mood.RELAXED])),
            mood=Mood(str(payload.get("mood", Mood.RELAXED.value))),
            emitted_at=datetime.fromisoformat(str(payload["emitted_at"])),
            factions=_parse_factions(payload["factions"]),
            resonance_level=ResonanceLevel(str(payload["resonance_level"])),
        )


@dataclass
class PeerState:
    signal: HaloSignal
    last_seen_at: datetime

    @property
    def is_faded(self) -> bool:
        return self.age_seconds > PEER_FADE_SECONDS

    @property
    def is_expired(self) -> bool:
        return self.age_seconds > PEER_EXPIRE_SECONDS

    @property
    def age_seconds(self) -> float:
        return (datetime.now(UTC) - self.last_seen_at).total_seconds()

    def display_signal(self) -> HaloSignal:
        if not self.is_faded:
            return self.signal

        return HaloSignal(
            halo_id=self.signal.halo_id,
            name=self.signal.name,
            presence=Presence.OFFLINE,
            activity="연결 끊김",
            detail="signal faded",
            halo_color=HALO_COLORS[Mood.DISCONNECTED],
            mood=Mood.DISCONNECTED,
            emitted_at=self.signal.emitted_at,
            factions=self.signal.factions,
            resonance_level=self.signal.resonance_level,
        )


def _parse_factions(value: object) -> tuple[Faction, ...]:
    if not isinstance(value, list):
        raise TypeError("factions must be a list")
    return normalize_factions(tuple(Faction(str(item)) for item in value))
