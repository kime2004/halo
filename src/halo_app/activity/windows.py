from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from sys import platform


@dataclass(frozen=True)
class ActiveWindow:
    process_name: str
    title: str
    display_name: str = ""


def get_active_window() -> ActiveWindow:
    if platform != "win32":
        return ActiveWindow(process_name="", title="")

    try:
        return _get_active_window_windows()
    except Exception:
        return ActiveWindow(process_name="", title="")


def _get_active_window_windows() -> ActiveWindow:
    import ctypes
    from ctypes import wintypes

    import psutil

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextLengthW.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD

    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ActiveWindow(process_name="", title="")

    length = user32.GetWindowTextLengthW(hwnd)
    buffer = ctypes.create_unicode_buffer(length + 1)
    if length > 0:
        user32.GetWindowTextW(hwnd, buffer, length + 1)

    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    process_name = ""
    executable_path = ""
    if pid.value:
        try:
            process = psutil.Process(pid.value)
            try:
                process_name = process.name()
            except psutil.Error:
                process_name = ""
            try:
                executable_path = process.exe()
            except psutil.Error:
                executable_path = ""
        except psutil.Error:
            pass
    return ActiveWindow(
        process_name=process_name,
        title=buffer.value,
        display_name=display_name_for_window(process_name, buffer.value, executable_path),
    )


_TITLE_APP_SEPARATORS = (" - ", " – ", " — ")
_VERSION_INFO_KEYS = ("FileDescription", "ProductName")
_VERSION_INFO_FALLBACK_TRANSLATIONS = ((0x0409, 0x04B0), (0x0409, 0x04E4))


def display_name_for_window(process_name: str, title: str, executable_path: str = "") -> str:
    cleaned = _clean_window_title(title)
    metadata_name = _display_name_from_executable(executable_path)
    title_name = _display_name_from_title_suffix(cleaned, metadata_name)

    if title_name:
        return title_name
    if metadata_name:
        return metadata_name
    return _display_name_from_process_name(process_name)


def detail_for_window_title(title: str, app_display_name: str) -> str:
    cleaned = _clean_window_title(title)
    if not cleaned:
        return ""

    detail = _title_without_app_suffix(cleaned, app_display_name)
    if app_display_name and _normalize_display_name(detail) == _normalize_display_name(app_display_name):
        return ""
    return _clean_display_name(detail)


def _clean_window_title(title: str) -> str:
    cleaned = title.strip()
    for prefix in ("관리자:", "Administrator:"):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix) :].strip()
    for suffix in (" [Administrator]", " (Administrator)"):
        if cleaned.endswith(suffix):
            cleaned = cleaned[: -len(suffix)].strip()
    return cleaned


def _display_name_from_title_suffix(title: str, metadata_name: str) -> str:
    suffix = _title_suffix(title)
    if suffix and _should_use_title_suffix(suffix, metadata_name):
        return suffix
    return ""


def _title_suffix(title: str) -> str:
    for separator in _TITLE_APP_SEPARATORS:
        if separator in title:
            suffix = title.rsplit(separator, 1)[1].strip()
            if _looks_like_display_name(suffix):
                return suffix
    return ""


def _title_without_app_suffix(title: str, app_display_name: str) -> str:
    if not app_display_name:
        return title

    normalized_app = _normalize_display_name(app_display_name)
    for separator in _TITLE_APP_SEPARATORS:
        if separator not in title:
            continue

        prefix, suffix = title.rsplit(separator, 1)
        normalized_suffix = _normalize_display_name(suffix)
        if normalized_suffix and (
            normalized_suffix in normalized_app or normalized_app in normalized_suffix
        ):
            return prefix.strip()

    return title


def _should_use_title_suffix(suffix: str, metadata_name: str) -> bool:
    if not metadata_name:
        return True

    normalized_suffix = _normalize_display_name(suffix)
    normalized_metadata = _normalize_display_name(metadata_name)
    return normalized_suffix in normalized_metadata or normalized_metadata in normalized_suffix


def _display_name_from_process_name(process_name: str) -> str:
    if not process_name:
        return ""
    name = Path(process_name).stem
    return _clean_display_name(name.replace("_", " ").replace("-", " ")) or process_name


@lru_cache(maxsize=512)
def _display_name_from_executable(executable_path: str) -> str:
    if platform != "win32" or not executable_path:
        return ""

    try:
        candidates = _version_info_strings(executable_path)
    except Exception:
        return ""

    for candidate in candidates:
        display_name = _clean_display_name(candidate)
        if display_name and _looks_like_display_name(display_name):
            return display_name
    return ""


def _version_info_strings(executable_path: str) -> tuple[str, ...]:
    import ctypes
    from ctypes import wintypes

    version = ctypes.WinDLL("version", use_last_error=True)
    version.GetFileVersionInfoSizeW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD)]
    version.GetFileVersionInfoSizeW.restype = wintypes.DWORD
    version.GetFileVersionInfoW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
    version.GetFileVersionInfoW.restype = wintypes.BOOL
    version.VerQueryValueW.argtypes = [
        ctypes.c_void_p,
        wintypes.LPCWSTR,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(wintypes.UINT),
    ]
    version.VerQueryValueW.restype = wintypes.BOOL

    ignored = wintypes.DWORD()
    size = version.GetFileVersionInfoSizeW(executable_path, ctypes.byref(ignored))
    if size == 0:
        return ()

    buffer = ctypes.create_string_buffer(size)
    if not version.GetFileVersionInfoW(executable_path, 0, size, buffer):
        return ()

    translations = _version_info_translations(version, buffer)
    values: list[str] = []
    for language, codepage in translations:
        for key in _VERSION_INFO_KEYS:
            value = _version_info_string(version, buffer, language, codepage, key)
            if value:
                values.append(value)
    return tuple(values)


def _version_info_translations(version: object, buffer: object) -> tuple[tuple[int, int], ...]:
    import ctypes
    from ctypes import wintypes

    pointer = ctypes.c_void_p()
    length = wintypes.UINT()
    if not version.VerQueryValueW(buffer, r"\VarFileInfo\Translation", ctypes.byref(pointer), ctypes.byref(length)):
        return _VERSION_INFO_FALLBACK_TRANSLATIONS

    count = length.value // 4
    if count <= 0:
        return _VERSION_INFO_FALLBACK_TRANSLATIONS

    words = ctypes.cast(pointer, ctypes.POINTER(wintypes.WORD * (count * 2))).contents
    return tuple((words[index * 2], words[index * 2 + 1]) for index in range(count))


def _version_info_string(version: object, buffer: object, language: int, codepage: int, key: str) -> str:
    import ctypes
    from ctypes import wintypes

    pointer = ctypes.c_void_p()
    length = wintypes.UINT()
    query = rf"\StringFileInfo\{language:04x}{codepage:04x}\{key}"
    if not version.VerQueryValueW(buffer, query, ctypes.byref(pointer), ctypes.byref(length)):
        return ""
    if not pointer.value or length.value == 0:
        return ""
    return ctypes.wstring_at(pointer, length.value).rstrip("\x00")


def _clean_display_name(value: str) -> str:
    return " ".join(value.replace("\x00", " ").split()).strip()


def _looks_like_display_name(value: str) -> bool:
    cleaned = _clean_display_name(value)
    if not cleaned or len(cleaned) > 64:
        return False
    if any(marker in cleaned for marker in ("\\", "/", "://")):
        return False
    return any(character.isalnum() for character in cleaned)


def _normalize_display_name(value: str) -> str:
    return "".join(character.lower() for character in value if character.isalnum())
