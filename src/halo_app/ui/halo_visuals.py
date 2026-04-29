from __future__ import annotations

import math
from dataclasses import dataclass

from PyQt6.QtGui import QColor

from halo_app.core.models import HaloSignal, Mood


_TAU = math.tau
_DEFAULT_COLOR = QColor("#FFF4D6")


@dataclass(frozen=True)
class HaloVisualTarget:
    red: float
    green: float
    blue: float
    radius: float
    ring_width: float
    glow_width: float
    body_alpha: float
    aura_alpha: float
    afterglow_alpha: float
    interference_alpha: float
    interference_span: float
    interference_count: int
    highlight_alpha: float
    speed: float
    wobble: float
    disorder: float
    flicker: float
    field_alpha: float


@dataclass
class HaloVisualState:
    red: float
    green: float
    blue: float
    radius: float
    ring_width: float
    glow_width: float
    body_alpha: float
    aura_alpha: float
    afterglow_alpha: float
    interference_alpha: float
    interference_span: float
    interference_count: int
    highlight_alpha: float
    speed: float
    wobble: float
    disorder: float
    flicker: float
    field_alpha: float
    phase: float
    scan_phase: float

    @classmethod
    def from_target(cls, target: HaloVisualTarget, seed: float) -> "HaloVisualState":
        return cls(
            red=target.red,
            green=target.green,
            blue=target.blue,
            radius=target.radius,
            ring_width=target.ring_width,
            glow_width=target.glow_width,
            body_alpha=target.body_alpha,
            aura_alpha=target.aura_alpha,
            afterglow_alpha=target.afterglow_alpha,
            interference_alpha=target.interference_alpha,
            interference_span=target.interference_span,
            interference_count=target.interference_count,
            highlight_alpha=target.highlight_alpha,
            speed=target.speed,
            wobble=target.wobble,
            disorder=target.disorder,
            flicker=target.flicker,
            field_alpha=target.field_alpha,
            phase=seed % _TAU,
            scan_phase=(seed * 0.61) % _TAU,
        )

    def step(self, target: HaloVisualTarget, elapsed: float, *, reduced_motion: bool) -> None:
        factor = 1.0 - math.exp(-elapsed / (0.38 if reduced_motion else 0.24))
        self.red = _approach(self.red, target.red, factor)
        self.green = _approach(self.green, target.green, factor)
        self.blue = _approach(self.blue, target.blue, factor)
        self.radius = _approach(self.radius, target.radius, factor)
        self.ring_width = _approach(self.ring_width, target.ring_width, factor)
        self.glow_width = _approach(self.glow_width, target.glow_width, factor)
        self.body_alpha = _approach(self.body_alpha, target.body_alpha, factor)
        self.aura_alpha = _approach(self.aura_alpha, target.aura_alpha, factor)
        self.afterglow_alpha = _approach(self.afterglow_alpha, target.afterglow_alpha, factor)
        self.interference_alpha = _approach(self.interference_alpha, target.interference_alpha, factor)
        self.interference_span = _approach(self.interference_span, target.interference_span, factor)
        self.highlight_alpha = _approach(self.highlight_alpha, target.highlight_alpha, factor)
        self.speed = _approach(self.speed, target.speed, factor)
        self.wobble = _approach(self.wobble, target.wobble, factor)
        self.disorder = _approach(self.disorder, target.disorder, factor)
        self.flicker = _approach(self.flicker, target.flicker, factor)
        self.field_alpha = _approach(self.field_alpha, target.field_alpha, factor)
        self.interference_count = target.interference_count

        phase_speed = min(self.speed, 0.075) if reduced_motion else self.speed
        self.phase = (self.phase + phase_speed * elapsed * _TAU) % _TAU
        self.scan_phase = (self.scan_phase + (0.045 + phase_speed * 0.28) * elapsed * _TAU) % _TAU

    def color(self) -> QColor:
        return QColor(_channel(self.red), _channel(self.green), _channel(self.blue))


def visual_target_for(signal: HaloSignal) -> HaloVisualTarget:
    color = _mood_color(signal)
    values = _TARGET_VALUES[signal.mood]
    return HaloVisualTarget(
        red=color.redF() * 255.0,
        green=color.greenF() * 255.0,
        blue=color.blueF() * 255.0,
        radius=values.radius,
        ring_width=values.ring_width,
        glow_width=values.glow_width,
        body_alpha=values.body_alpha,
        aura_alpha=values.aura_alpha,
        afterglow_alpha=values.afterglow_alpha,
        interference_alpha=values.interference_alpha,
        interference_span=values.interference_span,
        interference_count=values.interference_count,
        highlight_alpha=values.highlight_alpha,
        speed=values.speed,
        wobble=values.wobble,
        disorder=values.disorder,
        flicker=values.flicker,
        field_alpha=values.field_alpha,
    )


def visual_seed(halo_id: str) -> float:
    value = 0
    for char in halo_id:
        value = (value * 33 + ord(char)) & 0xFFFFFFFF
    return (value % 6283) / 1000.0


@dataclass(frozen=True)
class _MoodTargetValues:
    radius: float
    ring_width: float
    glow_width: float
    body_alpha: float
    aura_alpha: float
    afterglow_alpha: float
    interference_alpha: float
    interference_span: float
    interference_count: int
    highlight_alpha: float
    speed: float
    wobble: float
    disorder: float
    flicker: float
    field_alpha: float


_TARGET_VALUES: dict[Mood, _MoodTargetValues] = {
    Mood.FOCUSED: _MoodTargetValues(
        radius=76.0,
        ring_width=2.55,
        glow_width=10.0,
        body_alpha=0.96,
        aura_alpha=0.38,
        afterglow_alpha=0.68,
        interference_alpha=0.54,
        interference_span=24.0,
        interference_count=2,
        highlight_alpha=0.92,
        speed=0.13,
        wobble=0.18,
        disorder=0.03,
        flicker=0.0,
        field_alpha=0.23,
    ),
    Mood.RELAXED: _MoodTargetValues(
        radius=74.0,
        ring_width=2.75,
        glow_width=11.6,
        body_alpha=0.90,
        aura_alpha=0.48,
        afterglow_alpha=0.76,
        interference_alpha=0.40,
        interference_span=30.0,
        interference_count=2,
        highlight_alpha=0.68,
        speed=0.085,
        wobble=0.34,
        disorder=0.06,
        flicker=0.0,
        field_alpha=0.28,
    ),
    Mood.BUSY: _MoodTargetValues(
        radius=77.0,
        ring_width=2.7,
        glow_width=12.4,
        body_alpha=0.94,
        aura_alpha=0.54,
        afterglow_alpha=0.86,
        interference_alpha=0.82,
        interference_span=38.0,
        interference_count=4,
        highlight_alpha=0.82,
        speed=0.25,
        wobble=0.28,
        disorder=0.22,
        flicker=0.0,
        field_alpha=0.40,
    ),
    Mood.AWAY: _MoodTargetValues(
        radius=72.0,
        ring_width=2.0,
        glow_width=9.0,
        body_alpha=0.72,
        aura_alpha=0.26,
        afterglow_alpha=0.42,
        interference_alpha=0.26,
        interference_span=18.0,
        interference_count=2,
        highlight_alpha=0.30,
        speed=0.045,
        wobble=0.12,
        disorder=0.05,
        flicker=0.0,
        field_alpha=0.12,
    ),
    Mood.REVEL: _MoodTargetValues(
        radius=75.0,
        ring_width=2.55,
        glow_width=11.0,
        body_alpha=0.88,
        aura_alpha=0.44,
        afterglow_alpha=0.76,
        interference_alpha=0.66,
        interference_span=34.0,
        interference_count=3,
        highlight_alpha=0.76,
        speed=0.17,
        wobble=0.48,
        disorder=0.18,
        flicker=0.0,
        field_alpha=0.30,
    ),
    Mood.DISCONNECTED: _MoodTargetValues(
        radius=72.5,
        ring_width=1.95,
        glow_width=8.2,
        body_alpha=0.62,
        aura_alpha=0.20,
        afterglow_alpha=0.36,
        interference_alpha=0.30,
        interference_span=16.0,
        interference_count=3,
        highlight_alpha=0.22,
        speed=0.055,
        wobble=0.14,
        disorder=0.34,
        flicker=0.08,
        field_alpha=0.10,
    ),
}


def _mood_color(signal: HaloSignal) -> QColor:
    _safe_color(signal.halo_color)
    if signal.mood is Mood.FOCUSED:
        return QColor("#FFF4D6")
    if signal.mood is Mood.DISCONNECTED:
        return QColor("#C7B6FF")
    if signal.mood is Mood.AWAY:
        return QColor("#B7D8FF")
    if signal.mood is Mood.RELAXED:
        return QColor("#FFE9B3")
    if signal.mood is Mood.BUSY:
        return QColor("#FFC766")
    if signal.mood is Mood.REVEL:
        return QColor("#FFC9E0")
    return QColor(_DEFAULT_COLOR)


def _safe_color(value: str) -> QColor:
    color = QColor(value)
    return color if color.isValid() else QColor(_DEFAULT_COLOR)


def _approach(current: float, target: float, factor: float) -> float:
    return current + (target - current) * factor


def _channel(value: float) -> int:
    return max(0, min(255, int(round(value))))
