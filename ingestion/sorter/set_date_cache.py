"""Media metadata cache bookkeeping for sorter set-date resolution."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from ingestion.sorter.field_extraction import as_dict

from common.values.time_helpers import utc_now_iso_offset as _utc_now_iso_offset


@dataclass
class MediaCacheDetails:
    """Cache details associated with one media file during set-date resolution.

    Attributes:
        rel_posix: Media path relative to the unsorted root in POSIX form.
        inventory_entry: Inventory metadata used to seed cache state.
        cache_entry: Mutable metadata cache entry reused across candidate collection steps.
    """

    rel_posix: str
    inventory_entry: dict[str, Any]
    cache_entry: dict[str, Any] | None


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
    """Refresh the cache entry timestamp when metadata is updated.

    Args:
        entry: Cache entry to touch in place.
    """
    if entry is None:
        return
    entry["updated_at"] = _utc_now_iso_offset()


def update_media_metadata_cache_entry(
    entry: dict[str, Any] | None,
    **fields: Any,
) -> None:
    """Store cache fields and refresh the entry timestamp.

    Args:
        entry: Cache entry to update.
        **fields: Fields to merge into the cache entry.

    Side Effects:
        Mutates ``entry`` in place when present and stamps a fresh ``updated_at`` timestamp.
    """
    if entry is None:
        return
    entry.update(fields)
    touch_media_metadata_cache_entry(entry)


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


def load_media_metadata_cache(
    previous_report: dict[str, Any] | None,
    current_inventory: dict[str, dict[str, Any]],
    s3ctx: Any,
    *,
    s3_key_from_rel: Callable[[str, str], str] | None = None,
) -> dict[str, dict[str, Any]]:
    """Copy previous cache entries that still match current S3 file identities.

    Args:
        previous_report: Prior report with optional media metadata.
        current_inventory: Current inventory keyed by relative path.
        s3ctx: Remote context, or ``None`` to disable cache reuse.
        s3_key_from_rel: Callback that joins the remote prefix and relative path.

    Returns:
        Fresh entry dictionaries for nonempty cache entries with current file keys.

    Raises:
        ValueError: If a current S3 file has an ETag but lacks the key callback.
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


__all__ = [
    "load_media_metadata_cache",
    "MediaCacheDetails",
    "build_media_cache_details",
    "build_media_metadata_cache_key",
    "seed_media_metadata_cache_entry",
    "touch_media_metadata_cache_entry",
    "update_media_metadata_cache_entry",
]
