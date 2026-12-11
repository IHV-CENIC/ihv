"""Path identity and destination helpers for unsorted intake sets."""

from __future__ import annotations

from ingestion.storage.prefixes import sorted_location_prefix

from datetime import datetime, timezone
import re
from pathlib import Path
from typing import Any, Mapping, Sequence
from zoneinfo import ZoneInfo

from ingestion.contracts.source_normalization import normalize_source
from ingestion.contracts.filename_metadata import filename_metadata_date
from ingestion.storage.object_grouping import latest_timestamp
from ingestion.storage.s3_media_objects import S3MediaObject
from common.values.text_values import identifier_slug as _identifier_slug

REVIEW_BLOCK = "_review"
UNKNOWN_DATE = "_unknown_date"
DATE_FOLDER_RE = re.compile(r"^20\d{2}[-_]\d{1,2}[-_]\d{1,2}$")
KNOWN_SOURCE_TOKENS = frozenset({"a7cr", "glasses", "i360", "iphone", "m3m", "mini", "phone"})
_PACIFIC_TIME_ZONE = ZoneInfo("America/Los_Angeles")


def capture_date_for_set(
    files: Sequence[Mapping[str, Any]],
    relative_set_path: str,
    members: list[S3MediaObject],
) -> dict[str, str | None]:
    """Select capture dates, preferring XMP to container times for glasses videos.

    Args:
        files: Unsorted report file records with parsed filename metadata.
        relative_set_path: Grouped source path used for folder-date detection.
        members: Scanned objects whose modification times provide the final fallback.

    Returns:
        The selected capture date and its evidence source, or two ``None`` values when no
        usable date is available.
    """

    folder_date = _date_from_path(relative_set_path)
    filename_dates = [
        date_value
        for item in files
        for date_value in [filename_metadata_date(item["filename_metadata"])]
        if item["filename_metadata"].get("date_token") and date_value is not None
    ]
    if folder_date and source_from_path(relative_set_path) == "mini":
        unique_filename_dates = set(filename_dates)
        if len(unique_filename_dates) == 1:
            filename_date = unique_filename_dates.pop()
            try:
                datetime.strptime(filename_date, "%Y-%m-%d")
            except ValueError:
                pass
            else:
                if filename_date != folder_date:
                    return {"capture_date": filename_date, "source": "filename"}
    if folder_date:
        return {"capture_date": folder_date, "source": "path"}
    if filename_dates:
        return {"capture_date": min(filename_dates), "source": "filename"}
    embedded_date = min(
        (
            capture_date
            for item in files
            for metadata in [item.get("embedded_gps_metadata")]
            if isinstance(metadata, Mapping)
            for capture_date in [
                _pacific_capture_date(metadata.get("capture_datetime"), naive_is_utc=False)
            ]
            if capture_date is not None
        ),
        default=None,
    )
    prefer_xmp = source_from_path(relative_set_path) == "glasses" and any(
        item.get("media_kind") == "video" for item in files
    )
    if embedded_date is not None and not prefer_xmp:
        return {"capture_date": embedded_date, "source": "embedded_metadata"}
    xmp_date = min(
        (
            capture_date
            for item in files
            for metadata in [item.get("xmp_capture_metadata")]
            if isinstance(metadata, Mapping)
            for capture_date in [
                _pacific_capture_date(metadata.get("capture_datetime"), naive_is_utc=False)
            ]
            if capture_date is not None
        ),
        default=None,
    )
    if xmp_date is not None:
        return {"capture_date": xmp_date, "source": "xmp_sidecar"}
    if embedded_date is not None:
        return {"capture_date": embedded_date, "source": "embedded_metadata"}
    latest = latest_timestamp(members, lambda item: item.last_modified)
    if latest:
        fallback_date = _pacific_capture_date(latest, naive_is_utc=True)
        if fallback_date is not None:
            return {"capture_date": fallback_date, "source": "s3_last_modified"}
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
        f"{sorted_location_prefix(sorted_prefix, block_segment)}{date_segment}/"
        f"{source_segment}/{set_segment}/"
    )


def _date_from_path(relative_set_path: str) -> str | None:
    """Extract a normalized capture date from a dated path segment."""

    for part in Path(relative_set_path).parts:
        if DATE_FOLDER_RE.match(part):
            fields = re.split(r"[-_]", part)
            return f"{int(fields[0]):04d}-{int(fields[1]):02d}-{int(fields[2]):02d}"
    return None


def _pacific_capture_date(value: object, *, naive_is_utc: bool) -> str | None:
    """Return an ISO Pacific-local date from one timestamp-like value."""

    if not isinstance(value, str) or not value.strip():
        return None
    normalized = value.strip().replace("Z", "+00:00")
    try:
        timestamp = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(
            tzinfo=timezone.utc if naive_is_utc else _PACIFIC_TIME_ZONE
        )
    return timestamp.astimezone(_PACIFIC_TIME_ZONE).date().isoformat()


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
