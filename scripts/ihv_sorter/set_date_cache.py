"""Media metadata cache and candidate helpers for sorter set-date resolution.

The helpers in this module infer candidate dates from filenames, filesystem timestamps,
embedded metadata, and cached S3 inventory details so the set-date resolver can pick a final
date with consistent provenance.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from ihv_sorter.field_extraction import as_dict

METADATA_DATE_TAGS = (
    "DateTimeOriginal",
    "CreateDate",
    "MediaCreateDate",
    "TrackCreateDate",
    "ContentCreateDate",
    "CreationDate",
    "FileCreateDate",
)


@dataclass(frozen=True)
class SetDateCandidate:
    """A date candidate paired with the media file and source that produced it."""

    date: dt.date
    media_file: Path
    source: str


@dataclass
class MediaCacheDetails:
    """Cache details associated with one media file during set-date resolution."""

    rel_posix: str
    inventory_entry: dict[str, Any]
    cache_entry: dict[str, Any] | None


def infer_date_from_name(text: str) -> str | None:
    """Infer a YYYY-MM-DD date string from a text fragment.

    Args:
        text: Text that may contain a compact date.

    Returns:
        A normalized date string or ``None`` when no date is found.
    """
    match = re.search(r"(20\d{2})(\d{2})(\d{2})", text)
    if not match:
        return None
    return f"{match.group(1)}-{match.group(2)}-{match.group(3)}"


def parse_date_text(value: str | None) -> dt.date | None:
    """Parse a date string into a ``datetime.date``.

    Args:
        value: Date text in ``YYYY-MM-DD`` or ``YYYY:MM:DD`` form.

    Returns:
        The parsed date or ``None`` when the value is empty or invalid.
    """
    if not value:
        return None
    match = re.search(r"(20\d{2})[:\-](\d{2})[:\-](\d{2})", value)
    if not match:
        return None
    try:
        return dt.date(
            int(match.group(1)),
            int(match.group(2)),
            int(match.group(3)),
        )
    except ValueError:
        return None


def infer_filename_date_for_path(path: Path) -> tuple[dt.date | None, str | None]:
    """Infer a date candidate from a file path and its parent directory.

    Args:
        path: Path to the media file being inspected.

    Returns:
        A tuple of parsed date and the text fragment that produced it.
    """
    candidates = [path.name]
    if path.parent != path:
        candidates.append(path.parent.name)
    candidates.append(path.as_posix())
    for candidate in candidates:
        inferred = infer_date_from_name(candidate)
        parsed = parse_date_text(inferred)
        if parsed is not None:
            return parsed, candidate
    return None, None


def extract_metadata_capture_date(
    media_file: Path,
    use_exiftool: bool,
    exiftool_cmd: str,
) -> tuple[dt.date | None, str | None]:
    """Extract the first usable capture date from embedded metadata.

    Args:
        media_file: Media file to inspect.
        use_exiftool: Whether embedded metadata extraction is enabled.
        exiftool_cmd: Exiftool command to invoke.

    Returns:
        A tuple of parsed date and the metadata tag that produced it.
    """
    if not use_exiftool:
        return None, None

    cmd = [
        exiftool_cmd,
        "-json",
        *(f"-{tag}" for tag in METADATA_DATE_TAGS),
        str(media_file),
    ]
    try:
        proc = subprocess.run(
            cmd,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except (OSError, subprocess.SubprocessError):
        return None, None

    if proc.returncode != 0:
        return None, None

    try:
        payload = json.loads(proc.stdout or "[]")
    except json.JSONDecodeError:
        return None, None

    if not isinstance(payload, list) or not payload or not isinstance(payload[0], dict):
        return None, None

    metadata = as_dict(payload[0])
    for tag in METADATA_DATE_TAGS:
        parsed = parse_date_text(str(metadata.get(tag) or ""))
        if parsed is not None:
            return parsed, tag
    return None, None


def _require_s3_key_from_rel(
    s3_key_from_rel: Callable[[str, str], str] | None,
) -> Callable[[str, str], str]:
    """Require a helper for translating relative paths into S3 keys.

    Args:
        s3_key_from_rel: Optional callback supplied by the caller.

    Returns:
        The callback when present.

    Raises:
        ValueError: If the callback is missing.
    """
    if s3_key_from_rel is None:
        raise ValueError("s3_key_from_rel is required for S3 media metadata helpers")
    return s3_key_from_rel


def build_media_metadata_cache_key(
    rel_posix: str,
    inventory_entry: dict[str, Any],
    s3ctx: Any,
    *,
    s3_key_from_rel: Callable[[str, str], str] | None = None,
) -> str | None:
    """Build the cache key used for metadata derived from one S3 object.

    Args:
        rel_posix: Relative path to the media file.
        inventory_entry: Inventory metadata for the file.
        s3ctx: Optional S3 context; when absent no cache key is built.
        s3_key_from_rel: Optional callback for translating paths into S3 keys.

    Returns:
        A stable cache key or ``None`` when no cache entry should be used.
    """
    if s3ctx is None:
        return None
    etag = str(inventory_entry.get("etag") or "").strip()
    if not etag:
        return None
    key_from_rel = _require_s3_key_from_rel(s3_key_from_rel)
    return f"{key_from_rel(s3ctx.prefix, rel_posix)}#{etag}"


def load_media_metadata_cache(
    previous_report: dict[str, Any] | None,
    current_inventory: dict[str, dict[str, Any]],
    s3ctx: Any,
    *,
    s3_key_from_rel: Callable[[str, str], str] | None = None,
) -> dict[str, dict[str, Any]]:
    """Load a filtered media-metadata cache from a previous report.

    Args:
        previous_report: Prior JSON report payload, if available.
        current_inventory: Current inventory keyed by relative path.
        s3ctx: Optional S3 context; when absent no cache is loaded.
        s3_key_from_rel: Optional callback for translating paths into S3 keys.

    Returns:
        The subset of cached metadata that still matches the current inventory.
    """
    if previous_report is None or s3ctx is None:
        return {}

    raw_cache = as_dict(previous_report.get("media_metadata"))
    if not raw_cache:
        return {}

    valid_keys: set[str] = set()
    for rel_path, entry in current_inventory.items():
        if entry.get("type") != "file":
            continue
        cache_key = build_media_metadata_cache_key(
            rel_path,
            entry,
            s3ctx,
            s3_key_from_rel=s3_key_from_rel,
        )
        if cache_key is not None:
            valid_keys.add(cache_key)

    media_metadata: dict[str, dict[str, Any]] = {}
    for cache_key, entry in raw_cache.items():
        entry = as_dict(entry)
        if cache_key not in valid_keys or not entry:
            continue
        media_metadata[cache_key] = dict(entry)
    return media_metadata


def seed_media_metadata_cache_entry(
    media_metadata: dict[str, dict[str, Any]],
    cache_key: str | None,
    media_file: Path,
    rel_posix: str,
    inventory_entry: dict[str, Any],
    s3ctx: Any,
    *,
    s3_key_from_rel: Callable[[str, str], str] | None = None,
) -> dict[str, Any] | None:
    """Seed or reuse the metadata cache entry for one media file.

    Args:
        media_metadata: Mutable cache indexed by cache key.
        cache_key: Cache key for the current media file.
        media_file: Media file being cached.
        rel_posix: Relative path to the media file.
        inventory_entry: Inventory metadata for the media file.
        s3ctx: Optional S3 context for remote media.
        s3_key_from_rel: Optional callback for translating paths into S3 keys.

    Returns:
        The cached entry when one is available, otherwise ``None``.
    """
    if cache_key is None:
        return None

    entry = dict(media_metadata.get(cache_key) or {})
    entry.setdefault("file_name", media_file.name)
    entry.setdefault("rel_path", rel_posix)
    if s3ctx is not None:
        key_from_rel = _require_s3_key_from_rel(s3_key_from_rel)
        entry.setdefault("s3_key", key_from_rel(s3ctx.prefix, rel_posix))
        entry.setdefault("etag", inventory_entry.get("etag"))
        entry.setdefault("last_modified_raw", inventory_entry.get("modified"))
    media_metadata[cache_key] = entry
    return entry


def touch_media_metadata_cache_entry(entry: dict[str, Any] | None) -> None:
    """Refresh the cache entry timestamp when metadata is updated."""
    if entry is None:
        return
    entry["updated_at"] = dt.datetime.now(dt.timezone.utc).isoformat()


def build_media_cache_details(
    media_file: Path,
    *,
    unsorted_root: Path,
    inventory: dict[str, dict[str, Any]],
    media_metadata: dict[str, dict[str, Any]],
    s3ctx: Any,
    s3_key_from_rel: Callable[[str, str], str] | None = None,
) -> MediaCacheDetails:
    """Build the cache bookkeeping needed for one media file.

    Args:
        media_file: Media file being inspected.
        unsorted_root: Root directory for unsorted media.
        inventory: Inventory data keyed by relative path.
        media_metadata: Mutable cache of metadata details.
        s3ctx: Optional S3 context for remote media.
        s3_key_from_rel: Optional callback for translating paths into S3 keys.

    Returns:
        Cache details describing the file and its backing metadata entry.
    """
    rel_posix = media_file.relative_to(unsorted_root).as_posix()
    inventory_entry = inventory.get(rel_posix, {})
    cache_key = build_media_metadata_cache_key(
        rel_posix,
        inventory_entry,
        s3ctx,
        s3_key_from_rel=s3_key_from_rel,
    )
    cache_entry = seed_media_metadata_cache_entry(
        media_metadata,
        cache_key,
        media_file,
        rel_posix,
        inventory_entry,
        s3ctx,
        s3_key_from_rel=s3_key_from_rel,
    )
    return MediaCacheDetails(
        rel_posix=rel_posix,
        inventory_entry=inventory_entry,
        cache_entry=cache_entry,
    )


def collect_set_date_candidates(
    media_files: list[Path],
    *,
    unsorted_root: Path,
    inventory: dict[str, dict[str, Any]],
    media_metadata: dict[str, dict[str, Any]],
    s3ctx: Any,
    s3_key_from_rel: Callable[[str, str], str] | None = None,
) -> tuple[list[SetDateCandidate], list[SetDateCandidate], dict[Path, MediaCacheDetails]]:
    """Collect filename and LastModified candidates for each media file.

    Args:
        media_files: Ordered media files in the current set.
        unsorted_root: Root directory for unsorted media.
        inventory: Inventory data keyed by relative path.
        media_metadata: Mutable cache of metadata details.
        s3ctx: Optional S3 context for remote media.
        s3_key_from_rel: Optional callback for translating paths into S3 keys.

    Returns:
        Filename candidates, LastModified candidates, and per-file cache details.
    """
    filename_candidates: list[SetDateCandidate] = []
    last_modified_candidates: list[SetDateCandidate] = []
    media_details: dict[Path, MediaCacheDetails] = {}
    last_modified_source = "S3 LastModified" if s3ctx is not None else "filesystem mtime"

    for media_file in media_files:
        details = build_media_cache_details(
            media_file,
            unsorted_root=unsorted_root,
            inventory=inventory,
            media_metadata=media_metadata,
            s3ctx=s3ctx,
            s3_key_from_rel=s3_key_from_rel,
        )
        media_details[media_file] = details

        parsed, source_text = infer_filename_date_for_path(media_file)
        if parsed is not None:
            filename_source = source_text or media_file.name
            filename_candidates.append(
                SetDateCandidate(
                    date=parsed,
                    media_file=media_file,
                    source=filename_source,
                )
            )
            if details.cache_entry is not None:
                details.cache_entry["filename_date"] = parsed.isoformat()
                details.cache_entry["filename_source"] = filename_source
                touch_media_metadata_cache_entry(details.cache_entry)

        modified_raw = str(details.inventory_entry.get("modified") or "") or None
        modified_date = parse_date_text(modified_raw)
        if modified_date is not None:
            last_modified_candidates.append(
                SetDateCandidate(
                    date=modified_date,
                    media_file=media_file,
                    source=last_modified_source,
                )
            )
            if details.cache_entry is not None:
                details.cache_entry["last_modified_date"] = modified_date.isoformat()
                details.cache_entry["last_modified_source"] = last_modified_source
                details.cache_entry["last_modified_raw"] = modified_raw
                touch_media_metadata_cache_entry(details.cache_entry)

    return filename_candidates, last_modified_candidates, media_details


def select_earliest_set_date_candidate(
    candidates: list[SetDateCandidate],
) -> SetDateCandidate | None:
    """Select the earliest candidate, breaking ties by path name.

    Args:
        candidates: Candidate dates to consider.

    Returns:
        The earliest candidate or ``None`` when the list is empty.
    """
    if not candidates:
        return None
    return min(candidates, key=lambda item: (item.date, item.media_file.as_posix()))


__all__ = [
    "METADATA_DATE_TAGS",
    "MediaCacheDetails",
    "SetDateCandidate",
    "build_media_cache_details",
    "build_media_metadata_cache_key",
    "collect_set_date_candidates",
    "extract_metadata_capture_date",
    "infer_date_from_name",
    "infer_filename_date_for_path",
    "load_media_metadata_cache",
    "parse_date_text",
    "seed_media_metadata_cache_entry",
    "select_earliest_set_date_candidate",
    "touch_media_metadata_cache_entry",
]
