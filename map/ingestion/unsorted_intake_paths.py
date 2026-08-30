"""Path identity and destination helpers for unsorted intake sets."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Mapping, Sequence

from map.ingestion.source_normalization import normalize_source
from map.ingestion.filename_metadata import filename_metadata_date
from map.ingestion.grouping_helpers import latest_timestamp
from map.ingestion.s3_media_objects import S3MediaObject
from map.ingestion.value_helpers import identifier_slug as _identifier_slug

REVIEW_BLOCK = "_review"
UNKNOWN_DATE = "_unknown_date"
DATE_FOLDER_RE = re.compile(r"^20\d{2}[-_]\d{1,2}[-_]\d{1,2}$")
KNOWN_SOURCE_TOKENS = frozenset({"a7cr", "glasses", "i360", "iphone", "m3m", "mini", "phone"})


def capture_date_for_set(
    files: Sequence[Mapping[str, Any]],
    relative_set_path: str,
    members: list[S3MediaObject],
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
    embedded_dates = sorted(
        {
            str(metadata["capture_datetime"])[:10]
            for item in files
            for metadata in [item.get("embedded_gps_metadata")]
            if isinstance(metadata, Mapping)
            and isinstance(metadata.get("capture_datetime"), str)
            and re.fullmatch(r"20\d{2}-\d{2}-\d{2}", str(metadata["capture_datetime"])[:10])
        }
    )
    if embedded_dates:
        return {"capture_date": embedded_dates[0], "source": "embedded_metadata"}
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
    if first in KNOWN_SOURCE_TOKENS:
        return first
    for index, part in enumerate(parts[:-1]):
        if DATE_FOLDER_RE.match(part):
            source = normalize_source(parts[index + 1])
            if source in KNOWN_SOURCE_TOKENS:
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
    slug = _identifier_slug(base)
    if slug:
        return slug
    return _identifier_slug(relative_set_path) or "unsorted-set"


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


def _segment(value: str) -> str:
    """Sanitize one destination path segment for the proposed sorted prefix."""

    clean = re.sub(r"[^\w.-]+", "_", value.strip())
    clean = clean.strip(".")
    return clean or "unknown"


__all__ = [
    "capture_date_for_set",
    "set_id_for_path",
    "set_name_from_path",
    "sorting_destination_prefix",
    "source_from_path",
]
