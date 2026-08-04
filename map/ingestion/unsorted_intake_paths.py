"""Path grouping and identity helpers for unsorted intake sets."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Mapping, Sequence

from map.ingestion.dataset_contracts import normalize_source
from map.ingestion.filename_metadata import filename_metadata_date
from map.ingestion.grouping_helpers import latest_timestamp
from map.ingestion.s3_scanner import SortedMediaObject
from map.ingestion.unsorted_intake_i360 import i360_group_path
from scripts.ihv_sorter.dji_capture_keys import groupable_dji_capture_key

REVIEW_BLOCK = "_review"
UNKNOWN_DATE = "_unknown_date"
DATE_FOLDER_RE = re.compile(r"^20\d{2}[-_]\d{1,2}[-_]\d{1,2}$")
DJI_SET_RE = re.compile(r"^DJI_20\d{10}_\d{3}")
INDIVIDUAL_MEDIA_SOURCE_TOKENS = frozenset({"glasses", "iphone", "phone"})


def group_path(relative_path: str) -> str:
    """Collapse a relative object path into the grouping key for one capture set."""

    parts = [part for part in Path(relative_path).parts if part not in {"", "."}]
    if not parts:
        return ""
    if len(parts) == 1:
        return parts[0]
    source = normalize_source(parts[0])
    if source == "i360":
        i360_group = i360_group_path(relative_path)
        if i360_group is not None:
            return i360_group
    if source == "mini":
        mini_group = _mini_group_path(parts)
        if mini_group is None:
            raise ValueError(
                "Unsupported Mini intake object; expected a DJI timestamp/index filename: "
                f"{relative_path}"
            )
        return mini_group
    if source in INDIVIDUAL_MEDIA_SOURCE_TOKENS:
        return _individual_media_group_path(parts)
    if source in {"m3m", "mini"}:
        for index, part in enumerate(parts[1:], start=1):
            if DJI_SET_RE.match(part):
                return "/".join(parts[: index + 1])
        if "DCIM" in parts:
            dcim_index = parts.index("DCIM")
            return "/".join(parts[: min(len(parts), dcim_index + 2)])
    parent = str(Path(relative_path).parent)
    return "" if parent == "." else parent


def capture_date_for_set(
    files: Sequence[Mapping[str, Any]],
    relative_set_path: str,
    members: list[SortedMediaObject],
) -> dict[str, str | None]:
    """Infer the best capture date from path, filename, or S3 timestamps.

    Args:
        files: Unsorted report file records with parsed filename metadata.
        relative_set_path: Grouped source path used for folder-date detection.
        members: Scanned objects whose modification times provide the final fallback.

    Returns:
        The selected capture date and its evidence source, or two ``None`` values when no
        usable date is available.
    """

    folder_date = _date_from_path(relative_set_path)
    if folder_date:
        return {"capture_date": folder_date, "source": "path"}
    filename_dates = [
        date_value
        for item in files
        for date_value in [filename_metadata_date(item["filename_metadata"])]
        if item["filename_metadata"].get("date_token") and date_value is not None
    ]
    if filename_dates:
        return {"capture_date": sorted(filename_dates)[0], "source": "filename"}
    latest = latest_timestamp(members, lambda item: item.last_modified)
    if latest:
        return {"capture_date": latest[:10], "source": "s3_last_modified"}
    return {"capture_date": None, "source": None}


def source_from_path(relative_set_path: str) -> str:
    """Infer the capture source from the leading relative path segment."""

    parts = [part for part in Path(relative_set_path).parts if part not in {"", "."}]
    if not parts:
        return "unknown"
    first = normalize_source(parts[0])
    if first in {"glasses", "i360", "iphone", "m3m", "mini", "phone"}:
        return first
    for index, part in enumerate(parts[:-1]):
        if DATE_FOLDER_RE.match(part):
            source = normalize_source(parts[index + 1])
            if source in {"glasses", "i360", "iphone", "m3m", "mini", "phone"}:
                return source
    return "unknown"


def set_name_from_path(relative_set_path: str) -> str:
    """Return the human-facing set name for a relative set path."""

    name = Path(relative_set_path).name
    return name or "unknown"


def set_id_for_path(
    source: str,
    capture_date: str | None,
    set_name: str,
    relative_set_path: str,
) -> str:
    """Build a stable slug identifier for one unsorted media set."""

    base = "-".join([source or "unknown", capture_date or "unknown-date", set_name])
    slug = re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-")
    if slug:
        return slug
    return re.sub(r"[^a-z0-9]+", "-", relative_set_path.lower()).strip("-") or "unsorted-set"


def sorting_destination_prefix(
    sorted_prefix: str,
    *,
    block_id: str | None,
    capture_date: str | None,
    source: str,
    set_name: str,
) -> str:
    """Build the sanitized destination prefix for one sorting candidate."""

    block_segment = _segment(block_id or REVIEW_BLOCK)
    date_segment = _segment(capture_date or UNKNOWN_DATE)
    source_segment = _segment(source)
    set_segment = _segment(set_name)
    return (
        f"{sorted_prefix.strip('/')}/{block_segment}/{date_segment}/"
        f"{source_segment}/{set_segment}/"
    )


def _date_from_path(relative_set_path: str) -> str | None:
    """Extract a normalized capture date from a dated path segment."""

    for part in Path(relative_set_path).parts:
        if DATE_FOLDER_RE.match(part):
            fields = re.split(r"[-_]", part)
            return f"{int(fields[0]):04d}-{int(fields[1]):02d}-{int(fields[2]):02d}"
    return None


def _mini_group_path(parts: Sequence[str]) -> str | None:
    """Return a timestamp-keyed Mini capture group when filenames expose one."""

    path = Path(*parts)
    capture_key = groupable_dji_capture_key(path)
    if not capture_key:
        return None
    return "/".join([*parts[:-1], capture_key])


def _individual_media_group_path(parts: Sequence[str]) -> str:
    """Return a per-file stem group for loose phone and glasses folders."""

    path = Path(*parts)
    stem_path = path.with_suffix("") if path.suffix else path
    return stem_path.as_posix()


def _segment(value: str) -> str:
    """Sanitize one destination path segment for the proposed sorted prefix."""

    clean = re.sub(r"[^\w.-]+", "_", value.strip())
    clean = clean.strip(".")
    return clean or "unknown"


__all__ = [
    "capture_date_for_set",
    "group_path",
    "set_id_for_path",
    "set_name_from_path",
    "sorting_destination_prefix",
    "source_from_path",
]
