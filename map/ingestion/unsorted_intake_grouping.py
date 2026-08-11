"""Own source-specific capture grouping for unsorted intake objects."""

from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path

from map.ingestion.dataset_contracts import normalize_source
from map.ingestion.unsorted_intake_i360 import i360_group_path
from scripts.ihv_sorter.dji_capture_keys import groupable_dji_capture_key


DJI_SET_RE = re.compile(r"^DJI_20\d{10}_\d{3}")
INDIVIDUAL_MEDIA_SOURCE_TOKENS = frozenset({"glasses", "iphone", "phone"})


def group_path(relative_path: str) -> str:
    """Collapse a relative object path into one source-specific capture-set key.

    Args:
        relative_path: Object path relative to the unsorted intake prefix.

    Returns:
        Stable path key used to group all members of one capture set.

    Raises:
        ValueError: If a Mini object does not have a supported DJI capture key, or an I360
            object violates the direct I360 grouping contract.
    """

    parts = [part for part in Path(relative_path).parts if part not in {"", "."}]
    if not parts:
        return ""
    if len(parts) == 1:
        return parts[0]

    source = normalize_source(parts[0])
    if source == "i360":
        return i360_group_path(relative_path) or _parent_group_path(relative_path)
    if source == "mini":
        return _required_mini_group_path(parts, relative_path=relative_path)
    if source in INDIVIDUAL_MEDIA_SOURCE_TOKENS:
        return _individual_media_group_path(parts)
    if source == "m3m":
        return _m3m_group_path(parts, relative_path=relative_path)
    return _parent_group_path(relative_path)


def _required_mini_group_path(parts: Sequence[str], *, relative_path: str) -> str:
    """Return a Mini capture key or reject unsupported Mini intake objects.

    Args:
        parts: Normalized path components for the intake object.
        relative_path: Original path included in validation errors.

    Returns:
        Timestamp-keyed Mini capture group.

    Raises:
        ValueError: If the filename does not expose a supported DJI capture key.
    """

    capture_key = groupable_dji_capture_key(Path(*parts))
    if capture_key:
        return "/".join([*parts[:-1], capture_key])
    raise ValueError(
        "Unsupported Mini intake object; expected a DJI timestamp/index filename: "
        f"{relative_path}"
    )


def _individual_media_group_path(parts: Sequence[str]) -> str:
    """Return a per-file stem group for loose phone and glasses folders.

    Args:
        parts: Normalized path components for the intake object.

    Returns:
        Object path with only its final filename suffix removed.
    """

    path = Path(*parts)
    stem_path = path.with_suffix("") if path.suffix else path
    return stem_path.as_posix()


def _m3m_group_path(parts: Sequence[str], *, relative_path: str) -> str:
    """Return the nearest capture-folder grouping for an M3M object.

    Args:
        parts: Normalized path components for the intake object.
        relative_path: Original path used for the generic parent fallback.

    Returns:
        First DJI capture folder, first child below ``DCIM``, or the object's parent path.
    """

    for index, part in enumerate(parts[1:], start=1):
        if DJI_SET_RE.match(part):
            return "/".join(parts[: index + 1])
    if "DCIM" in parts:
        dcim_index = parts.index("DCIM")
        return "/".join(parts[: min(len(parts), dcim_index + 2)])
    return _parent_group_path(relative_path)


def _parent_group_path(relative_path: str) -> str:
    """Return an object's parent path, normalizing the current directory to empty."""

    parent = str(Path(relative_path).parent)
    return "" if parent == "." else parent


__all__ = ["group_path"]
