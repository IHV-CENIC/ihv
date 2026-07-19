"""Cache-backed metadata helpers for sorter set-date resolution."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any, Callable

from scripts.ihv_sorter.field_extraction import as_dict, text_field
from scripts.ihv_sorter.media_analysis import analyze_localized_media_file
from scripts.ihv_sorter.set_date_cache import (
    MediaCacheDetails,
    build_media_metadata_cache_key,
    update_media_metadata_cache_entry,
)
from scripts.ihv_sorter.set_date_candidates import (
    SetDateCandidate,
    extract_metadata_capture_date,
    parse_date_text,
)


def load_media_metadata_cache(
    previous_report: dict[str, Any] | None,
    current_inventory: dict[str, dict[str, Any]],
    s3ctx: Any,
    *,
    s3_key_from_rel: Callable[[str, str], str] | None = None,
) -> dict[str, dict[str, Any]]:
    """Load a filtered media-metadata cache from a previous report."""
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


def resolve_metadata_date_candidate(
    media_files: list[Path],
    *,
    unsorted_root: Path,
    inventory: dict[str, dict[str, Any]],
    media_metadata: dict[str, dict[str, Any]],
    media_details: dict[Path, MediaCacheDetails],
    filename_candidate: SetDateCandidate | None,
    last_modified_candidate: SetDateCandidate | None,
    s3ctx: Any,
    use_exiftool: bool,
    exiftool_cmd: str,
    s3_key_from_rel: Callable[[str, str], str] | None = None,
    ensure_s3_media_local: Callable[[Any, Path], Any] | None = None,
) -> tuple[SetDateCandidate | None, bool]:
    """Resolve an embedded-metadata date candidate for the current media set."""
    metadata_target = None
    if filename_candidate is not None:
        metadata_target = filename_candidate.media_file
    elif last_modified_candidate is not None:
        metadata_target = last_modified_candidate.media_file
    elif media_files:
        metadata_target = media_files[0]
    if metadata_target is None:
        return None, False

    details = media_details.get(metadata_target)
    if details is None:
        return None, False

    cache_entry = details.cache_entry
    cached_metadata_date = parse_date_text(text_field(cache_entry, "metadata_date"))
    if cached_metadata_date is not None:
        metadata_source = text_field(cache_entry, "metadata_source")
        return (
            SetDateCandidate(
                date=cached_metadata_date,
                media_file=metadata_target,
                source=metadata_source,
            ),
            True,
        )

    if filename_candidate is not None or last_modified_candidate is not None:
        return None, False

    parsed, tag = analyze_localized_media_file(
        metadata_target,
        s3ctx=s3ctx,
        analyze_local_file=lambda local_media: extract_metadata_capture_date(
            local_media,
            use_exiftool=use_exiftool,
            exiftool_cmd=exiftool_cmd,
        ),
        ensure_s3_media_local=ensure_s3_media_local,
        missing_s3_helper_message=(
            "ensure_s3_media_local is required for S3 set-date extraction"
        ),
    )

    if parsed is None:
        return None, False

    update_media_metadata_cache_entry(
        cache_entry,
        metadata_date=parsed.isoformat(),
        metadata_source=tag,
        metadata_file=metadata_target.name,
    )

    return (
        SetDateCandidate(
            date=parsed,
            media_file=metadata_target,
            source=tag or "",
        ),
        False,
    )


def record_created_date_resolution(
    media_details: dict[Path, MediaCacheDetails],
    *,
    created_file: Path | None,
    created_date: dt.date,
    resolved_via: str,
) -> None:
    """Persist the chosen created-date resolution back into the cache entry."""
    if created_file is None:
        return
    details = media_details.get(created_file)
    if details is None or details.cache_entry is None:
        return
    update_media_metadata_cache_entry(
        details.cache_entry,
        created_date=created_date.isoformat(),
        resolved_via=resolved_via,
    )
