"""Build sorter media sets from transport-independent source inventories.

Filesystem and S3 traversal owners expose the same lazy source contract to this module. The
shared policy applies source filters before loading media, routes each supported source to its
set builder, and enforces the run-wide set limit in one place.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Protocol

from scripts.ihv_sorter.models import MediaSet
from scripts.ihv_sorter.scan_discovery_i360 import build_i360_video_sets
from scripts.ihv_sorter.scan_discovery_media import folder_media_files, source_media_groups
from scripts.ihv_sorter.scan_discovery_sources import (
    VIDEO_EXTS,
    build_generic_folder_sets,
    build_m3m_folder_sets,
    build_mini_timestamp_sets,
)


class MediaSourceInventory(Protocol):
    """Describe one lazily loaded media source discovered by a transport owner.

    Attributes:
        name: Source label used for filtering and emitted media sets.
        root: Local or virtual root anchoring discovered media paths.
    """

    @property
    def name(self) -> str:
        """Return the source label used for filtering and emitted sets."""
        ...

    @property
    def root(self) -> Path:
        """Return the local or virtual root anchoring media paths."""
        ...

    def media_files(self) -> list[Path]:
        """Load the source's supported media paths in transport-defined order."""
        ...


def _build_source_sets(source: MediaSourceInventory) -> list[MediaSet]:
    """Build media sets for one loaded source inventory.

    Args:
        source: Lazy local or S3 source inventory.

    Returns:
        Source-specific media sets in deterministic discovery order.
    """

    source_name = source.name
    source_key = source_name.lower()
    media_files = source.media_files()

    if source_key == "i360":
        return build_i360_video_sets(
            source_name,
            [path for path in media_files if path.suffix.lower() in VIDEO_EXTS],
        )

    if source_key in {"mini", "m3m"}:
        groups = source_media_groups(
            source.root,
            media_files,
            recursive_child_folders=source_key == "mini",
        )
        if source_key == "mini":
            return build_mini_timestamp_sets(
                source_key,
                source_root=groups.source_root,
                child_media_files=groups.child_media_files,
                loose_media=groups.loose_media,
            )
        return build_m3m_folder_sets(
            source_key,
            source_root=groups.source_root,
            child_media_files=groups.child_media_files,
            loose_media=groups.loose_media,
        )

    return build_generic_folder_sets(source_name, folder_media_files(media_files))


def discover_media_sets(
    sources: Iterable[MediaSourceInventory],
    *,
    max_sets: int = 0,
    include_sources: set[str] | None = None,
) -> list[MediaSet]:
    """Convert lazy source inventories into the media sets for one sorter run.

    Source filtering happens before a source performs its filesystem or S3 media load. A
    positive limit is shared across sources and may truncate the final source's sets.

    Args:
        sources: Transport-specific inventories in discovery order.
        max_sets: Maximum number of sets to return, or ``0`` for no limit.
        include_sources: Optional lowercase source-name filter.

    Returns:
        Discovered media sets in source and source-specific set order.
    """

    sets: list[MediaSet] = []
    for source in sources:
        if include_sources and source.name.lower() not in include_sources:
            continue

        discovered_sets = _build_source_sets(source)
        if max_sets <= 0:
            sets.extend(discovered_sets)
            continue

        remaining = max_sets - len(sets)
        if remaining <= 0:
            break
        sets.extend(discovered_sets[:remaining])
        if len(sets) >= max_sets:
            break

    return sets


__all__ = [
    "MediaSourceInventory",
    "discover_media_sets",
]
