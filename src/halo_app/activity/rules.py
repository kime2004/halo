from __future__ import annotations

from importlib import resources
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum

import yaml

from halo_app.activity.windows import detail_for_window_title
from halo_app.core.models import HALO_COLORS, Mood


class DetailMode(StrEnum):
    WINDOW_TITLE = "window_title"
    APP_NAME = "app_name"
    HIDDEN = "hidden"


ALLOWED_DETAIL_MODES = tuple(mode.value for mode in DetailMode)
ALLOWED_MOODS = tuple(mood.value for mood in Mood)
_DEFAULT_RULES_RESOURCE = "default_rules.yaml"


@dataclass(frozen=True)
class MatchConditions:
    process_any: tuple[str, ...] = field(default_factory=tuple)
    title_any: tuple[str, ...] = field(default_factory=tuple)
    title_regex: tuple[re.Pattern[str], ...] = field(default_factory=tuple)

    def matches(self, process_name: str, window_title: str) -> bool:
        hay_process = process_name.lower()
        hay_title = window_title.lower()

        if any(pattern.lower() in hay_process for pattern in self.process_any):
            return True
        if any(pattern.lower() in hay_title for pattern in self.title_any):
            return True
        if any(pattern.search(window_title) for pattern in self.title_regex):
            return True

        return False


@dataclass(frozen=True)
class ActivityRule:
    rule_id: str
    label: str
    when: MatchConditions
    mood: Mood = Mood.RELAXED
    detail: DetailMode = DetailMode.WINDOW_TITLE

    def matches(self, process_name: str, window_title: str) -> bool:
        return self.when.matches(process_name, window_title)

    @property
    def halo_color(self) -> str:
        return HALO_COLORS[self.mood]


@dataclass(frozen=True)
class PrivacyPolicy:
    default_detail: DetailMode = DetailMode.WINDOW_TITLE
    hide_title_for: tuple[str, ...] = field(default_factory=tuple)

    def app_name_for(self, process_name: str, app_display_name: str) -> str:
        if self._must_hide_title(process_name):
            return ""
        return app_display_name or process_name

    def detail_for(
        self,
        process_name: str,
        window_title: str,
        app_display_name: str,
        requested: DetailMode | None = None,
    ) -> str:
        mode = requested or self.default_detail
        if self._must_hide_title(process_name):
            mode = DetailMode.HIDDEN

        if mode == DetailMode.WINDOW_TITLE:
            return detail_for_window_title(window_title, app_display_name)
        if mode == DetailMode.APP_NAME:
            return app_display_name or process_name
        return ""

    def _must_hide_title(self, process_name: str) -> bool:
        hay_process = process_name.lower()
        return any(pattern.lower() in hay_process for pattern in self.hide_title_for)


@dataclass(frozen=True)
class RuleSet:
    activities: tuple[ActivityRule, ...]
    privacy: PrivacyPolicy = field(default_factory=PrivacyPolicy)

    def classify(self, process_name: str, window_title: str) -> ActivityRule | None:
        for activity in self.activities:
            if activity.matches(process_name, window_title):
                return activity
        return None


def default_rules() -> RuleSet:
    raw = _yaml_mapping(_default_rules_text(), _DEFAULT_RULES_RESOURCE)
    activities_raw = raw.get("activities")
    if not isinstance(activities_raw, list) or not activities_raw:
        raise ValueError(f"{_DEFAULT_RULES_RESOURCE} must define a non-empty activities list")

    return RuleSet(
        activities=tuple(_activity_from_dict(item) for item in activities_raw),
        privacy=_privacy_from_dict(raw.get("privacy", {}), PrivacyPolicy()),
    )


def _default_rules_text() -> str:
    return resources.files("halo_app.activity").joinpath(_DEFAULT_RULES_RESOURCE).read_text(encoding="utf-8")


def _yaml_mapping(text: str, source: str) -> dict[str, object]:
    raw = yaml.safe_load(text) or {}
    if not isinstance(raw, dict):
        raise ValueError(f"{source} must contain a mapping")
    return raw


def _activity_from_dict(item: object) -> ActivityRule:
    if not isinstance(item, dict):
        raise ValueError("activity entry must be a mapping")
    rule_id = str(item.get("id", "")).strip()
    if not rule_id:
        raise ValueError("activity entry must define id")
    if "label" not in item:
        raise ValueError(f"activity '{rule_id}' must define label")
    if not isinstance(item.get("when"), dict):
        raise ValueError(f"activity '{rule_id}' must define when")

    mood = _parse_mood(item.get("mood", Mood.RELAXED.value))
    detail = _parse_detail_mode(item.get("detail", DetailMode.WINDOW_TITLE.value))
    when = item["when"]
    return ActivityRule(
        rule_id=rule_id,
        label=str(item["label"]),
        mood=mood,
        detail=detail,
        when=MatchConditions(
            process_any=_tuple_of_str(when.get("process_any", [])),
            title_any=_tuple_of_str(when.get("title_any", [])),
            title_regex=_tuple_of_regex(when.get("title_regex", [])),
        ),
    )


def _privacy_from_dict(item: object, defaults: PrivacyPolicy) -> PrivacyPolicy:
    if item is None:
        item = {}
    if not isinstance(item, dict):
        raise ValueError("privacy must be a mapping")

    return PrivacyPolicy(
        default_detail=_parse_detail_mode(item.get("default_detail", defaults.default_detail.value)),
        hide_title_for=_tuple_of_str(item.get("hide_title_for", defaults.hide_title_for)),
    )


def _parse_mood(value: object) -> Mood:
    try:
        return Mood(str(value))
    except ValueError as exc:
        allowed = ", ".join(ALLOWED_MOODS)
        raise ValueError(f"invalid mood '{value}'. Expected one of: {allowed}") from exc


def _parse_detail_mode(value: object) -> DetailMode:
    try:
        return DetailMode(str(value))
    except ValueError as exc:
        allowed = ", ".join(ALLOWED_DETAIL_MODES)
        raise ValueError(f"invalid detail '{value}'. Expected one of: {allowed}") from exc


def _tuple_of_str(values: object) -> tuple[str, ...]:
    if values is None:
        return ()
    if isinstance(values, str):
        return (values,)
    if not isinstance(values, Sequence):
        raise ValueError("expected a string or list of strings")
    return tuple(str(value) for value in values)


def _tuple_of_regex(values: object) -> tuple[re.Pattern[str], ...]:
    patterns: list[re.Pattern[str]] = []
    for pattern in _tuple_of_str(values):
        try:
            patterns.append(re.compile(pattern, flags=re.IGNORECASE))
        except re.error as exc:
            raise ValueError(f"invalid title_regex '{pattern}': {exc}") from exc
    return tuple(patterns)
