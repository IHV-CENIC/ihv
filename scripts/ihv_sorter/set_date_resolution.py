"""Set-date resolution helpers for the unsorted-media sorter."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from ihv_sorter.set_date_cache import (
    MediaCacheDetails,
    SetDateCandidate,
    build_media_cache_details,
    collect_set_date_candidates,
    extract_metadata_capture_date,
    parse_date_text,
    select_earliest_set_date_candidate,
    touch_media_metadata_cache_entry,
)


@dataclass
class SetDateInfo:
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


def resolve_metadata_target(
    media_files: list[Path],
    *,
    filename_candidate: SetDateCandidate | None,
    last_modified_candidate: SetDateCandidate | None,
) -> Path | None:
    if filename_candidate is not None:
        return filename_candidate.media_file
    if last_modified_candidate is not None:
        return last_modified_candidate.media_file
    if media_files:
        return media_files[0]
    return None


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
    metadata_target = resolve_metadata_target(
        media_files,
        filename_candidate=filename_candidate,
        last_modified_candidate=last_modified_candidate,
    )
    if metadata_target is None:
        return None, False

    details = media_details.get(metadata_target)
    if details is None:
        details = build_media_cache_details(
            metadata_target,
            unsorted_root=unsorted_root,
            inventory=inventory,
            media_metadata=media_metadata,
            s3ctx=s3ctx,
            s3_key_from_rel=s3_key_from_rel,
        )
        media_details[metadata_target] = details

    cache_entry = details.cache_entry
    cached_metadata_date = parse_date_text(
        str(cache_entry.get("metadata_date") or "") if cache_entry is not None else None
    )
    if cached_metadata_date is not None:
        metadata_source = str(cache_entry.get("metadata_source") or "") if cache_entry else ""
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

    if s3ctx is not None:
        if ensure_s3_media_local is None:
            raise ValueError("ensure_s3_media_local is required for S3 set-date extraction")
        with ensure_s3_media_local(s3ctx, metadata_target) as local_media:
            parsed, tag = extract_metadata_capture_date(
                local_media,
                use_exiftool=use_exiftool,
                exiftool_cmd=exiftool_cmd,
            )
    else:
        parsed, tag = extract_metadata_capture_date(
            metadata_target,
            use_exiftool=use_exiftool,
            exiftool_cmd=exiftool_cmd,
        )

    if parsed is None:
        return None, False

    if cache_entry is not None:
        cache_entry["metadata_date"] = parsed.isoformat()
        cache_entry["metadata_source"] = tag
        cache_entry["metadata_file"] = metadata_target.name
        touch_media_metadata_cache_entry(cache_entry)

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
    if created_file is None:
        return
    details = media_details.get(created_file)
    if details is None or details.cache_entry is None:
        return
    details.cache_entry["created_date"] = created_date.isoformat()
    details.cache_entry["resolved_via"] = resolved_via
    touch_media_metadata_cache_entry(details.cache_entry)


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
    filename_candidates, last_modified_candidates, media_details = collect_set_date_candidates(
        media_set.media_files,
        unsorted_root=unsorted_root,
        inventory=inventory,
        media_metadata=media_metadata,
        s3ctx=s3ctx,
        s3_key_from_rel=s3_key_from_rel,
    )
    filename_candidate = select_earliest_set_date_candidate(filename_candidates)
    last_modified_candidate = select_earliest_set_date_candidate(last_modified_candidates)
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
    "record_created_date_resolution",
    "resolve_created_date_candidate",
    "resolve_metadata_date_candidate",
    "resolve_metadata_target",
]
