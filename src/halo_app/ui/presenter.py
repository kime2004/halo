from __future__ import annotations

from halo_app.application.state import HaloSessionState
from halo_app.core.models import HaloSignal, format_factions
from halo_app.ui.view_models import HaloRenderState


_LAW_GLYPHS = ("a̴̬̚", "ḃ̵̫", "c̶̪̍", "d̴̤̏", "e̵̮͆", "ḟ̶̯", "g̴̥̍", "ḧ̵̦́", "i̶̙̇", "j̴̡͝", "k̵̮̍", "l̶̯̈́", "m̴̬̾", "ṉ̵̇", "o̶̤͝", "p̴̫̍")


def halo_render_states(state: HaloSessionState) -> list[HaloRenderState]:
    if state.local_signal is None:
        return []

    rings = [_render_state(state.local_signal, is_self=True)]
    rings.extend(_render_state(signal, is_self=False) for signal in state.peer_signals)
    return rings


def _render_state(signal: HaloSignal, *, is_self: bool) -> HaloRenderState:
    return HaloRenderState(signal, is_self=is_self, law_mark=law_mark(signal.halo_id))


def law_mark(halo_id: str) -> str:
    compact = "".join(ch.lower() for ch in halo_id if ch.isalnum())[-8:]
    if not compact:
        return ""

    values = []
    for ch in compact:
        try:
            values.append(int(ch, 16))
        except ValueError:
            values.append(ord(ch) % len(_LAW_GLYPHS))
    return "".join(_LAW_GLYPHS[value % len(_LAW_GLYPHS)] for value in values)
