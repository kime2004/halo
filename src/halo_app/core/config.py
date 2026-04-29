from __future__ import annotations

import json
import os
import uuid
from pathlib import Path

from halo_app.core.models import DEFAULT_DISPLAY_NAME, Faction, Identity, ResonanceLevel, normalize_factions


APP_DIR_NAME = "Halo"


def config_dir() -> Path:
    base = os.getenv("APPDATA")
    if base:
        return Path(base) / APP_DIR_NAME
    return Path.home() / ".config" / "halo"


def identity_path() -> Path:
    return config_dir() / "identity.json"


def load_identity() -> Identity | None:
    path = identity_path()
    if not path.exists():
        return None

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return Identity(
            halo_id=_required_str(data, "halo_id"),
            name=_required_str(data, "name"),
            factions=_required_factions(data, "factions"),
            resonance_level=_required_resonance_level(data, "resonance_level"),
            reduced_motion=_required_bool(data, "reduced_motion"),
        )
    except (json.JSONDecodeError, KeyError, TypeError, ValueError):
        path.unlink(missing_ok=True)
        return None


def save_identity(identity: Identity) -> None:
    path = identity_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "halo_id": identity.halo_id,
        "name": identity.name,
        "factions": [faction.value for faction in identity.factions],
        "resonance_level": identity.resonance_level.value,
        "reduced_motion": identity.reduced_motion,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def create_identity(
    name: str,
    factions: tuple[Faction, ...],
    resonance_level: ResonanceLevel = ResonanceLevel.PUBLIC,
    reduced_motion: bool = False,
) -> Identity:
    normalized = name.strip() or DEFAULT_DISPLAY_NAME
    suffix = uuid.uuid4().hex[:8]
    halo_id = f"{normalized.lower().replace(' ', '_')}_{suffix}"
    identity = Identity(
        halo_id=halo_id,
        name=normalized,
        factions=normalize_factions(factions),
        resonance_level=resonance_level,
        reduced_motion=reduced_motion,
    )
    save_identity(identity)
    return identity


def _required_str(data: object, key: str) -> str:
    if not isinstance(data, dict):
        raise TypeError("identity data must be a mapping")
    value = data[key]
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"identity field '{key}' must be a non-empty string")
    return value


def _required_factions(data: object, key: str) -> tuple[Faction, ...]:
    if not isinstance(data, dict):
        raise TypeError("identity data must be a mapping")
    value = data[key]
    if not isinstance(value, list):
        raise ValueError(f"identity field '{key}' must be a list")
    return normalize_factions(tuple(Faction(str(item)) for item in value))


def _required_resonance_level(data: object, key: str) -> ResonanceLevel:
    if not isinstance(data, dict):
        raise TypeError("identity data must be a mapping")
    return ResonanceLevel(str(data[key]))


def _required_bool(data: object, key: str) -> bool:
    if not isinstance(data, dict):
        raise TypeError("identity data must be a mapping")
    value = data[key]
    if not isinstance(value, bool):
        raise ValueError(f"identity field '{key}' must be a boolean")
    return value
