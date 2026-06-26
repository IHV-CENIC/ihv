"""DJI capture filename key helpers shared by map intake and legacy sorter code."""

from __future__ import annotations

import re
from pathlib import Path

DJI_CAPTURE_RE = re.compile(
    r"^(?P<prefix>DJI_(?P<date>20\d{6})(?P<time>\d{6})(?:_(?P<seq>\d{3,4}))?)",
    re.IGNORECASE,
)
DJI_CAPTURE_GROUP_EXTENSIONS = frozenset({".jpg", ".jpeg", ".lrf", ".mp4", ".srt"})


def dji_capture_key(name: str) -> str:
    """Return the normalized DJI timestamp/index capture key for a filename.

    Args:
        name: File name or path segment to inspect.

    Returns:
        Uppercase ``DJI_YYYYMMDDHHMMSS[_NNN]`` prefix when the name starts with a
        DJI capture token, otherwise an empty string.
    """
    base = Path(name).stem
    match = DJI_CAPTURE_RE.match(base)
    if not match:
        return ""
    return match.group("prefix").upper()


def groupable_dji_capture_key(path: str | Path) -> str:
    """Return a DJI capture key for object types that can define Mini groups.

    Args:
        path: Object path or filename to inspect.

    Returns:
        A normalized capture key when the suffix participates in Mini timestamp grouping and
        the filename starts with a DJI capture token; otherwise an empty string.
    """
    item_path = Path(path)
    if item_path.suffix.lower() not in DJI_CAPTURE_GROUP_EXTENSIONS:
        return ""
    return dji_capture_key(item_path.name)


__all__ = [
    "DJI_CAPTURE_GROUP_EXTENSIONS",
    "DJI_CAPTURE_RE",
    "dji_capture_key",
    "groupable_dji_capture_key",
]
