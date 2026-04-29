from __future__ import annotations

import json

from halo_app.core.models import HaloSignal


def encode_signal(signal: HaloSignal) -> bytes:
    return (json.dumps(signal.to_dict(), ensure_ascii=False) + "\n").encode("utf-8")


def decode_signal(raw: bytes) -> HaloSignal:
    payload = json.loads(raw.decode("utf-8"))
    return HaloSignal.from_dict(payload)
