from __future__ import annotations

from dataclasses import dataclass

from halo_app.core.models import HaloSignal


@dataclass(frozen=True)
class HaloRenderState:
    signal: HaloSignal
    is_self: bool = False
    law_mark: str = ""
