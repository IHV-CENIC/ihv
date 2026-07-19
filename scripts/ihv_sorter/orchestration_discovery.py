"""Media-set discovery helpers for sorter orchestration."""

from __future__ import annotations

from pathlib import Path

from scripts.ihv_sorter.models import MediaSet, S3Context
from scripts.ihv_sorter.runtime import resolve_sorter_sources
from scripts.ihv_sorter.scan_discovery import discover_sets, discover_sets_from_s3


def discover_media_sets_for_source(
    unsorted_root: Path,
    *,
    s3ctx: S3Context | None,
    max_sets: int,
    include_sources: set[str],
) -> list[MediaSet]:
    """Discover media sets from either S3 or the local filesystem.

    Args:
        unsorted_root: Root directory for unsorted media.
        s3ctx: Optional S3 context for remote discovery.
        max_sets: Maximum number of sets to return.
        include_sources: Source names to include.

    Returns:
        Discovered media sets in scan order.
    """
    if s3ctx is not None:
        return discover_sets_from_s3(
            s3ctx,
            max_sets=max(0, max_sets),
            include_sources=include_sources,
        )
    return discover_sets(
        unsorted_root,
        max_sets=max(0, max_sets),
        include_sources=include_sources,
    )


def discover_sorter_media_sets(
    unsorted_root: Path,
    *,
    max_sets: int,
    source_args: list[str],
    s3ctx: S3Context | None,
) -> list[MediaSet]:
    """Discover the media sets the sorter should process.

    Args:
        unsorted_root: Root directory for unsorted media.
        max_sets: Maximum number of sets to return.
        source_args: Source filters supplied on the command line.
        s3ctx: Optional S3 context for remote discovery.

    Returns:
        Discovered media sets filtered by the requested sources.
    """
    return discover_media_sets_for_source(
        unsorted_root,
        s3ctx=s3ctx,
        max_sets=max_sets,
        include_sources=resolve_sorter_sources(source_args),
    )


__all__ = [
    "discover_media_sets_for_source",
    "discover_sorter_media_sets",
]
