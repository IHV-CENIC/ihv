"""Filename and LastModified candidate collection for sorter set-date resolution."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from scripts.ihv_sorter.set_date_cache import (
    MediaCacheDetails,
    build_media_cache_details,
    update_media_metadata_cache_entry,
)
from scripts.ihv_sorter.set_date_candidates import (
    SetDateCandidate,
    infer_filename_date_for_path,
    parse_date_text,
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

    Side Effects:
        Seeds and updates ``media_metadata`` entries as filename- and timestamp-derived
        evidence is discovered for each media file.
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
            update_media_metadata_cache_entry(
                details.cache_entry,
                filename_date=parsed.isoformat(),
                filename_source=filename_source,
            )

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
            update_media_metadata_cache_entry(
                details.cache_entry,
                last_modified_date=modified_date.isoformat(),
                last_modified_source=last_modified_source,
                last_modified_raw=modified_raw,
            )

    return filename_candidates, last_modified_candidates, media_details


__all__ = ["collect_set_date_candidates"]
