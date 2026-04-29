from __future__ import annotations

from pathlib import Path

from PyQt6.QtGui import QFont, QFontDatabase

from halo_app.core.models import Faction, Mood, Presence, ResonanceLevel


FALLBACK_FONT_FAMILY = "Malgun Gothic"
_FONT_DIR = Path(__file__).resolve().parents[1] / "assets" / "fonts"
_FACTION_SYMBOL_DIR = Path(__file__).resolve().parents[1] / "assets" / "faction_symbols"
_UI_FONT_FAMILY = FALLBACK_FONT_FAMILY
_RITUAL_FONT_FAMILY = FALLBACK_FONT_FAMILY
_FONTS_LOADED = False

TEXT_PRIMARY = "#F3EDD8"
TEXT_SECONDARY = "#BEB8A6"
TEXT_MUTED = "#847D70"

FACTION_ACCENTS: dict[Faction, str] = {
    Faction.LEX: "#F2C94C",
    Faction.NOTARY: "#6EA8FE",
    Faction.PILGRIMAGE: "#66D9C3",
    Faction.REVERIE: "#C792EA",
}

MOOD_LABELS: dict[Mood, str] = {
    Mood.FOCUSED: "집중",
    Mood.RELAXED: "여유",
    Mood.BUSY: "바쁨",
    Mood.AWAY: "자리비움",
    Mood.REVEL: "유희",
    Mood.DISCONNECTED: "연결 끊김",
}

PRESENCE_LABELS: dict[Presence, str] = {
    Presence.ONLINE: "온라인",
    Presence.IDLE: "유휴",
    Presence.AWAY: "자리비움",
    Presence.SILENT: "침묵",
    Presence.OFFLINE: "오프라인",
}

RESONANCE_LABELS: dict[ResonanceLevel, str] = {
    ResonanceLevel.PUBLIC: "공개",
    ResonanceLevel.LIMITED: "제한",
    ResonanceLevel.SILENT: "침묵",
}

RESONANCE_HELP: dict[ResonanceLevel, str] = {
    ResonanceLevel.PUBLIC: "활동과 상태를 주변 광륜에 공유합니다.",
    ResonanceLevel.LIMITED: "온라인과 자리비움 중심으로만 공유합니다.",
    ResonanceLevel.SILENT: "아무 정보도 보내지 않습니다.",
}


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    normalized = value.lstrip("#")
    if len(normalized) != 6:
        return 255, 255, 255
    return int(normalized[0:2], 16), int(normalized[2:4], 16), int(normalized[4:6], 16)


def load_app_fonts() -> None:
    global _FONTS_LOADED, _RITUAL_FONT_FAMILY, _UI_FONT_FAMILY

    if _FONTS_LOADED:
        return

    _FONTS_LOADED = True
    ridi = _load_font_family(_FONT_DIR / "RIDIBatang.otf")
    pretendard = _load_font_family(_FONT_DIR / "Pretendard-Medium.otf")

    # Load additional static weights into the same family for predictable QFont matching.
    _load_font_family(_FONT_DIR / "Pretendard-SemiBold.otf")

    _RITUAL_FONT_FAMILY = ridi or FALLBACK_FONT_FAMILY
    _UI_FONT_FAMILY = pretendard or FALLBACK_FONT_FAMILY


def ui_font_family_css() -> str:
    return _css_families(_UI_FONT_FAMILY)


def ritual_font_family_css() -> str:
    return _css_families(_RITUAL_FONT_FAMILY)


def ui_font(pixel_size: int, *, bold: bool = False, weight: QFont.Weight | None = None) -> QFont:
    font = QFont(_UI_FONT_FAMILY)
    font.setPixelSize(max(1, pixel_size))
    font.setWeight(weight or (QFont.Weight.DemiBold if bold else QFont.Weight.Medium))
    font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    return font


def ritual_font(pixel_size: int) -> QFont:
    font = QFont(_RITUAL_FONT_FAMILY)
    font.setPixelSize(max(1, pixel_size))
    font.setWeight(QFont.Weight.Normal)
    font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 100)
    font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    return font


def faction_symbol_path(faction: Faction) -> Path:
    return _FACTION_SYMBOL_DIR / f"{faction.name.lower()}.svg"


def _load_font_family(path: Path) -> str | None:
    if not path.exists():
        return None

    font_id = QFontDatabase.addApplicationFont(str(path))
    if font_id < 0:
        return None

    families = QFontDatabase.applicationFontFamilies(font_id)
    return families[0] if families else None


def _css_families(primary: str) -> str:
    escaped_primary = primary.replace('"', '\\"')
    escaped_fallback = FALLBACK_FONT_FAMILY.replace('"', '\\"')
    if primary == FALLBACK_FONT_FAMILY:
        return f'"{escaped_fallback}"'
    return f'"{escaped_primary}", "{escaped_fallback}"'
