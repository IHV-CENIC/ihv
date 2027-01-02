"""Build sorter media sets from transport-independent source inventories.

Filesystem and S3 traversal owners expose the same lazy source contract to this module. The
complete policy owns grouping and source-specific set construction. It applies source filters
before loading media and enforces the run-wide set limit in one place.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Protocol

from ingestion.sorter.dji_capture_keys import dji_capture_key
from ingestion.sorter.models import MediaSet
from ingestion.sorter.scan.discovery_i360 import (
    build_i360_video_sets as _build_i360_video_sets,
)
from ingestion.sorter.scan.discovery_media import VIDEO_EXTS

DIRECT_SOURCE_NAMES = frozenset({"i360", "m3m", "mini"})
MINI_TIMESTAMP_SET_MODE = "mini-timestamp-set"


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


def _partition_mini_timestamp_media(
    media_files: list[Path],
) -> dict[str, list[Path]]:
    """Split Mini files into DJI timestamp-keyed groups.

    Raises:
        ValueError: If a Mini media filename does not start with a supported DJI capture token.
    """
    groups: dict[str, list[Path]] = {}
    unsupported: list[Path] = []
    for media_file in sorted(media_files, key=lambda path: path.name.lower()):
        key = dji_capture_key(media_file.name)
        if key:
            groups.setdefault(key, []).append(media_file)
        else:
            unsupported.append(media_file)
    if unsupported:
        filenames = ", ".join(path.name for path in unsupported)
        raise ValueError(
            "Unsupported Mini media filename(s); expected DJI timestamp/index tokens: "
            f"{filenames}"
        )
    return groups


def _build_source_sets(source: MediaSourceInventory) -> list[MediaSet]:
    """Group one source by folder, with loose drone media last.

    M3M accepts only the root and its immediate children. Mini splits each folder
    by capture and rejects unsupported names even beyond the requested set limit.
    """
    kind = source.name.lower()
    files = source.media_files()
    if kind == "i360":
        return _build_i360_video_sets(
            source.name, [path for path in files if path.suffix.lower() in VIDEO_EXTS]
        )

    folders: dict[Path, list[Path]] = {}
    for path in files:
        folder = path.parent
        if kind == "m3m" and folder != source.root and folder.parent != source.root:
            continue
        folders.setdefault(folder, []).append(path)

    drone = kind in {"mini", "m3m"}
    ordered = sorted(
        folders, key=lambda folder: (drone and folder == source.root, folder.as_posix())
    )
    sets: list[MediaSet] = []
    for folder in ordered:
        if kind == "mini":
            groups = _partition_mini_timestamp_media(folders[folder])
            sets.extend(
                MediaSet(
                    source=kind,
                    mode=MINI_TIMESTAMP_SET_MODE,
                    set_path=folder / key,
                    media_files=group,
                )
                for key, group in sorted(groups.items())
            )
        else:
            sets.append(
                MediaSet(
                    source=kind if drone else source.name,
                    mode="folder-set",
                    set_path=folder,
                    media_files=sorted(folders[folder], key=lambda path: path.name),
                )
            )
    return sets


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

        discovered = _build_source_sets(source)
        if max_sets > 0 and len(sets) + len(discovered) >= max_sets:
            sets.extend(discovered[: max_sets - len(sets)])
            break
        sets.extend(discovered)

    return sets


__all__ = [
    "DIRECT_SOURCE_NAMES",
    "MediaSourceInventory",
    "discover_media_sets",
]
