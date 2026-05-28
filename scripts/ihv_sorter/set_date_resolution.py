"""Set-date resolution helpers for the unsorted-media sorter.

These helpers combine filename-derived dates, S3 LastModified timestamps, and embedded
metadata to resolve the final set date that gets recorded in the sorter outputs.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from ihv_sorter.field_extraction import as_dict, text_field
from ihv_sorter.media_analysis import analyze_localized_media_file
from ihv_sorter.set_date_cache import (
    MediaCacheDetails,
    SetDateCandidate,
    build_media_metadata_cache_key,
    collect_set_date_candidates,
    extract_metadata_capture_date,
    parse_date_text,
    update_media_metadata_cache_entry,
)


@dataclass
class SetDateInfo:
    """Resolved set-date details for one media set.

    Attributes:
        created_date: Final date recorded for the set.
        resolved_via: Label describing which candidate source won.
        metadata_date: Embedded-metadata date candidate, if one was found.
        metadata_source: Metadata tag or cache source behind ``metadata_date``.
        metadata_file: Media file that produced the metadata candidate.
        filename_date: Earliest filename-derived date candidate, if any.
        filename_source: Filename or path fragment that produced ``filename_date``.
        filename_file: Media file associated with the filename-derived candidate.
        last_modified_date: Earliest filesystem or S3 LastModified candidate, if any.
        last_modified_source: Label describing where ``last_modified_date`` came from.
        last_modified_file: Media file associated with the LastModified candidate.
        discrepancy_note: Optional human-readable note when candidate sources disagree.
    """

    created_date: str
    resolved_via: str
    metadata_date: str | None
    metadata_source: str | None
    metadata_file: str | None
    filename_date: str | None
    filename_source: str | None
    filename_file: str | None
    last_modified_date: str | None
    last_modified_source: str | None
    last_modified_file: str | None
    discrepancy_note: str | None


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
    """Resolve an embedded-metadata date candidate for the current media set.

    Args:
        media_files: Ordered media files in the current set.
        unsorted_root: Root directory for unsorted media.
        inventory: Optional inventory data keyed by relative path.
        media_metadata: Cached S3 metadata keyed by S3 object key.
        media_details: Per-file cache details that can be updated in place.
        filename_candidate: Earliest filename-derived date candidate, if any.
        last_modified_candidate: Earliest S3 LastModified-derived candidate, if any.
        s3ctx: Optional S3 context for remote media localization.
        use_exiftool: Whether embedded metadata should be sampled with exiftool.
        exiftool_cmd: Exiftool command to invoke when sampling metadata.
        s3_key_from_rel: Optional helper for converting relative paths to S3 keys.
        ensure_s3_media_local: Optional helper for localizing S3 media files.

    Returns:
        A tuple of the resolved candidate and a flag indicating whether it came from cache.
    """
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


def resolve_created_date_candidate(
    fallback_date: str,
    *,
    filename_candidate: SetDateCandidate | None,
    last_modified_candidate: SetDateCandidate | None,
    metadata_candidate: SetDateCandidate | None,
    metadata_from_cache: bool,
) -> tuple[dt.date, str, Path | None]:
    """Pick the final created-date value and explain how it was resolved.

    Args:
        fallback_date: Date string used when no other candidate is available.
        filename_candidate: Earliest filename-derived date candidate, if any.
        last_modified_candidate: Earliest S3 LastModified-derived candidate, if any.
        metadata_candidate: Embedded-metadata candidate, if any.
        metadata_from_cache: Whether the metadata candidate came from cache.

    Returns:
        A tuple of resolved date, resolution label, and source file path.
    """
    if filename_candidate is not None:
        return filename_candidate.date, "filename", filename_candidate.media_file
    if last_modified_candidate is not None:
        return (
            last_modified_candidate.date,
            last_modified_candidate.source or "filesystem mtime",
            last_modified_candidate.media_file,
        )
    if metadata_candidate is not None:
        return (
            metadata_candidate.date,
            "embedded metadata cache" if metadata_from_cache else "embedded metadata",
            metadata_candidate.media_file,
        )
    return parse_date_text(fallback_date) or dt.date.today(), "report date fallback", None


def build_set_date_discrepancy_note(
    media_set: Any,
    *,
    filename_candidate: SetDateCandidate | None,
    metadata_candidate: SetDateCandidate | None,
) -> str | None:
    """Build a note when filename and metadata dates differ meaningfully.

    Args:
        media_set: Media-set object describing the current group.
        filename_candidate: Earliest filename-derived date candidate, if any.
        metadata_candidate: Embedded-metadata candidate, if any.

    Returns:
        A human-readable discrepancy note or ``None`` when no note is needed.
    """
    if metadata_candidate is None or filename_candidate is None:
        return None

    delta_days = abs((metadata_candidate.date - filename_candidate.date).days)
    if delta_days <= 1:
        return None

    discrepancy_file = metadata_candidate.media_file.name or media_set.set_path.name
    return (
        "Filename date "
        f"{filename_candidate.date.isoformat()} and metadata date "
        f"{metadata_candidate.date.isoformat()} "
        f"for {discrepancy_file} "
        f"differ by {delta_days} days"
    )


def record_created_date_resolution(
    media_details: dict[Path, MediaCacheDetails],
    *,
    created_file: Path | None,
    created_date: dt.date,
    resolved_via: str,
) -> None:
    """Persist the chosen created-date resolution back into the cache entry.

    Args:
        media_details: Cache details keyed by media file path.
        created_file: Media file whose cache entry should be updated.
        created_date: Final created date that was resolved.
        resolved_via: Label describing which candidate won.
    """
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


def build_set_date_info(
    media_set: Any,
    fallback_date: str,
    unsorted_root: Path,
    inventory: dict[str, dict[str, Any]],
    media_metadata: dict[str, dict[str, Any]],
    s3ctx: Any,
    use_exiftool: bool,
    exiftool_cmd: str,
    *,
    s3_key_from_rel: Callable[[str, str], str] | None = None,
    ensure_s3_media_local: Callable[[Any, Path], Any] | None = None,
) -> SetDateInfo:
    """Resolve and package the final set-date information for a media set.

    Args:
        media_set: Media-set object describing the current group.
        fallback_date: Date string used when no other candidate is available.
        unsorted_root: Root directory for unsorted media.
        inventory: Optional inventory data keyed by relative path.
        media_metadata: Cached S3 metadata keyed by S3 object key.
        s3ctx: Optional S3 context for remote media localization.
        use_exiftool: Whether embedded metadata should be sampled with exiftool.
        exiftool_cmd: Exiftool command to invoke when sampling metadata.
        s3_key_from_rel: Optional helper for converting relative paths to S3 keys.
        ensure_s3_media_local: Optional helper for localizing S3 media files.

    Returns:
        A ``SetDateInfo`` payload summarizing the resolved date and provenance.
    """
    filename_candidates, last_modified_candidates, media_details = collect_set_date_candidates(
        media_set.media_files,
        unsorted_root=unsorted_root,
        inventory=inventory,
        media_metadata=media_metadata,
        s3ctx=s3ctx,
        s3_key_from_rel=s3_key_from_rel,
    )
    filename_candidate = min(
        filename_candidates,
        default=None,
        key=lambda item: (item.date, item.media_file.as_posix()),
    )
    last_modified_candidate = min(
        last_modified_candidates,
        default=None,
        key=lambda item: (item.date, item.media_file.as_posix()),
    )
    metadata_candidate, metadata_from_cache = resolve_metadata_date_candidate(
        media_set.media_files,
        unsorted_root=unsorted_root,
        inventory=inventory,
        media_metadata=media_metadata,
        media_details=media_details,
        filename_candidate=filename_candidate,
        last_modified_candidate=last_modified_candidate,
        s3ctx=s3ctx,
        use_exiftool=use_exiftool,
        exiftool_cmd=exiftool_cmd,
        s3_key_from_rel=s3_key_from_rel,
        ensure_s3_media_local=ensure_s3_media_local,
    )
    created_date, resolved_via, created_file = resolve_created_date_candidate(
        fallback_date,
        filename_candidate=filename_candidate,
        last_modified_candidate=last_modified_candidate,
        metadata_candidate=metadata_candidate,
        metadata_from_cache=metadata_from_cache,
    )
    discrepancy_note = build_set_date_discrepancy_note(
        media_set,
        filename_candidate=filename_candidate,
        metadata_candidate=metadata_candidate,
    )
    record_created_date_resolution(
        media_details,
        created_file=created_file,
        created_date=created_date,
        resolved_via=resolved_via,
    )

    return SetDateInfo(
        created_date=created_date.isoformat(),
        resolved_via=resolved_via,
        metadata_date=(
            metadata_candidate.date.isoformat() if metadata_candidate is not None else None
        ),
        metadata_source=(
            (metadata_candidate.source or None) if metadata_candidate is not None else None
        ),
        metadata_file=(
            metadata_candidate.media_file.name if metadata_candidate is not None else None
        ),
        filename_date=(
            filename_candidate.date.isoformat() if filename_candidate is not None else None
        ),
        filename_source=filename_candidate.source if filename_candidate is not None else None,
        filename_file=(
            filename_candidate.media_file.name if filename_candidate is not None else None
        ),
        last_modified_date=(
            last_modified_candidate.date.isoformat()
            if last_modified_candidate is not None
            else None
        ),
        last_modified_source=(
            last_modified_candidate.source if last_modified_candidate is not None else None
        ),
        last_modified_file=(
            last_modified_candidate.media_file.name
            if last_modified_candidate is not None
            else None
        ),
        discrepancy_note=discrepancy_note,
    )


__all__ = [
    "SetDateInfo",
    "build_set_date_discrepancy_note",
    "build_set_date_info",
    "load_media_metadata_cache",
    "record_created_date_resolution",
    "resolve_created_date_candidate",
    "resolve_metadata_date_candidate",
]
