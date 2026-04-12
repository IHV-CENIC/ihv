"""Set-date and media-metadata cache helpers for the unsorted-media sorter."""

from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

METADATA_DATE_TAGS = (
    "DateTimeOriginal",
    "CreateDate",
    "MediaCreateDate",
    "TrackCreateDate",
    "ContentCreateDate",
    "CreationDate",
    "FileCreateDate",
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


@dataclass(frozen=True)
class SetDateCandidate:
    date: dt.date
    media_file: Path
    source: str


@dataclass
class MediaCacheDetails:
    rel_posix: str
    inventory_entry: dict[str, Any]
    cache_entry: dict[str, Any] | None


def infer_date_from_name(text: str) -> str | None:
    match = re.search(r"(20\d{2})(\d{2})(\d{2})", text)
    if not match:
        return None
    return f"{match.group(1)}-{match.group(2)}-{match.group(3)}"


def parse_date_text(value: str | None) -> dt.date | None:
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

    metadata = payload[0]
    for tag in METADATA_DATE_TAGS:
        parsed = parse_date_text(str(metadata.get(tag) or ""))
        if parsed is not None:
            return parsed, tag
    return None, None


def _require_s3_key_from_rel(
    s3_key_from_rel: Callable[[str, str], str] | None,
) -> Callable[[str, str], str]:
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
    if previous_report is None or s3ctx is None:
        return {}

    raw_cache = previous_report.get("media_metadata")
    if not isinstance(raw_cache, dict):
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
        if cache_key not in valid_keys or not isinstance(entry, dict):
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
    if not candidates:
        return None
    return min(candidates, key=lambda item: (item.date, item.media_file.as_posix()))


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
    "MediaCacheDetails",
    "SetDateCandidate",
    "SetDateInfo",
    "build_media_metadata_cache_key",
    "build_set_date_discrepancy_note",
    "build_set_date_info",
    "collect_set_date_candidates",
    "extract_metadata_capture_date",
    "infer_date_from_name",
    "infer_filename_date_for_path",
    "load_media_metadata_cache",
    "parse_date_text",
    "record_created_date_resolution",
    "resolve_created_date_candidate",
    "resolve_metadata_date_candidate",
    "resolve_metadata_target",
    "seed_media_metadata_cache_entry",
    "select_earliest_set_date_candidate",
    "touch_media_metadata_cache_entry",
]
