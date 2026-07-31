"""Discover sorter media sources by traversing a local filesystem tree."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from scripts.ihv_sorter.models import MediaSet
from scripts.ihv_sorter.scan_discovery_media import collect_media_files_via_find
from scripts.ihv_sorter.scan_discovery_policy import discover_media_sets

_DIRECT_SOURCE_NAMES = {"i360", "m3m", "mini"}


@dataclass(frozen=True)
class _LocalMediaSource:
    """Lazy filesystem-backed inventory for one sorter source.

    Attributes:
        name: Source directory name used by sorter policy.
        root: Source directory whose descendants contain the media.
    """

    name: str
    root: Path

    def media_files(self) -> list[Path]:
        """Collect supported media recursively from the source directory."""
        return collect_media_files_via_find(self.root, recursive=True)


def _local_sources(unsorted_root: Path) -> list[_LocalMediaSource]:
    """Describe source roots beneath a local unsorted-media directory.

    Args:
        unsorted_root: Root directory to inspect.

    Returns:
        Lazy source inventories in deterministic directory order.
    """

    if unsorted_root.name.lower() in _DIRECT_SOURCE_NAMES:
        source_directories = [unsorted_root]
    else:
        source_directories = [
            path for path in sorted(unsorted_root.iterdir()) if path.is_dir()
        ]
    return [
        _LocalMediaSource(name=source_directory.name, root=source_directory)
        for source_directory in source_directories
    ]


def discover_local_media_sets(
    unsorted_root: Path,
    max_sets: int = 0,
    include_sources: set[str] | None = None,
) -> list[MediaSet]:
    """Discover media sets from a local unsorted-media tree.

    Args:
        unsorted_root: Root directory to scan.
        max_sets: Maximum number of sets to return, or ``0`` for no limit.
        include_sources: Optional lowercase source-name filter.

    Returns:
        Discovered media sets in source order.
    """

    return discover_media_sets(
        _local_sources(unsorted_root),
        max_sets=max_sets,
        include_sources=include_sources,
    )


__all__ = ["discover_local_media_sets"]
