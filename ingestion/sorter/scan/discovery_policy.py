"""Build sorter media sets from transport-independent source inventories.

Filesystem and S3 traversal owners expose the same lazy source contract to this module. The
complete policy owns grouping and source-specific set construction. It applies source filters
before loading media and enforces the run-wide set limit in one place.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from ingestion.sorter.dji_capture_keys import dji_capture_key
from ingestion.sorter.models import MediaSet
from ingestion.sorter.scan.discovery_i360 import (
    build_i360_video_sets as _build_i360_video_sets,
)
from ingestion.sorter.scan.discovery_media import VIDEO_EXTS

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


@dataclass(frozen=True)
class _SourceMediaGroups:
    """Media files partitioned into direct source-specific set-builder inputs.

    Attributes:
        source_root: Local or virtual root for the discovered source.
        child_media_files: Child folders mapped to their discovered media files.
        loose_media: Media files found directly under ``source_root``.
    """

    source_root: Path
    child_media_files: dict[Path, list[Path]]
    loose_media: list[Path]


def _folder_media_files(media_files: list[Path]) -> dict[Path, list[Path]]:
    """Group media files by their parent folder for folder-set discovery.

    Args:
        media_files: Media paths to group.

    Returns:
        Mapping of parent folder to media files in that folder.
    """

    folders: dict[Path, list[Path]] = {}
    for media_file in media_files:
        folders.setdefault(media_file.parent, []).append(media_file)
    return folders


def _source_media_groups(
    source_root: Path,
    media_files: list[Path],
    *,
    recursive_child_folders: bool,
) -> _SourceMediaGroups:
    """Partition source media into child-folder and loose media groups.

    Args:
        source_root: Local or virtual root for one source such as ``Mini`` or ``M3M``.
        media_files: Media paths already filtered to the source tree.
        recursive_child_folders: When true, any nested parent folder can become a child group.
            When false, only media directly inside an immediate child folder is grouped.

    Returns:
        Source media grouped into the shape consumed by drone set builders.
    """

    child_media_files: dict[Path, list[Path]] = {}
    loose_media: list[Path] = []

    for media_file in media_files:
        if media_file.parent == source_root:
            loose_media.append(media_file)
        elif recursive_child_folders or media_file.parent.parent == source_root:
            child_media_files.setdefault(media_file.parent, []).append(media_file)

    return _SourceMediaGroups(
        source_root=source_root,
        child_media_files=child_media_files,
        loose_media=loose_media,
    )


def _build_m3m_folder_sets(
    source_name: str,
    *,
    source_root: Path,
    child_media_files: dict[Path, list[Path]],
    loose_media: list[Path],
) -> list[MediaSet]:
    """Build M3M sets from immediate child folders plus loose root media.

    M3M has a folder-set contract: stills and videos in the same immediate child folder stay in
    one set. This deliberately differs from the I360 one-video-per-set owner.

    Args:
        source_name: Logical source label for the discovered M3M media.
        source_root: Source root directory used for loose-media sets.
        child_media_files: Immediate M3M child folders mapped to discovered media files.
        loose_media: Media files found directly under ``source_root``.

    Returns:
        Folder-based M3M media sets in deterministic path and filename order.
    """
    sets = [
        MediaSet(
            source=source_name,
            mode="folder-set",
            set_path=child_path,
            media_files=sorted(child_media_files[child_path], key=lambda path: path.name),
        )
        for child_path in sorted(child_media_files, key=lambda path: path.as_posix())
        if child_media_files[child_path]
    ]

    if loose_media:
        sets.append(
            MediaSet(
                source=source_name,
                mode="folder-set",
                set_path=source_root,
                media_files=sorted(loose_media, key=lambda path: path.name),
            )
        )

    return sets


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


def _build_mini_timestamp_sets(
    source_name: str,
    *,
    source_root: Path,
    child_media_files: dict[Path, list[Path]],
    loose_media: list[Path],
) -> list[MediaSet]:
    """Build Mini sets from DJI capture timestamp tokens instead of folder names.

    Args:
        source_name: Logical source label for the discovered media.
        source_root: Source root directory used for loose-media timestamp sets.
        child_media_files: Immediate child folders mapped to discovered media files.
        loose_media: Media files found directly under ``source_root``.

    Returns:
        Timestamp-keyed Mini media sets.
    """
    sets: list[MediaSet] = []
    for child_path in sorted(child_media_files, key=lambda path: path.as_posix()):
        groups = _partition_mini_timestamp_media(child_media_files[child_path])
        for key in sorted(groups):
            sets.append(
                MediaSet(
                    source=source_name,
                    mode=MINI_TIMESTAMP_SET_MODE,
                    set_path=child_path / key,
                    media_files=groups[key],
                )
            )
    loose_groups = _partition_mini_timestamp_media(loose_media)
    for key in sorted(loose_groups):
        sets.append(
            MediaSet(
                source=source_name,
                mode=MINI_TIMESTAMP_SET_MODE,
                set_path=source_root / key,
                media_files=loose_groups[key],
            )
        )

    return sets


def _build_generic_folder_sets(
    source_name: str,
    folder_media_files: dict[Path, list[Path]],
) -> list[MediaSet]:
    """Build folder-based sets for generic source trees.

    Args:
        source_name: Logical source label for the discovered media.
        folder_media_files: Folder paths mapped to discovered media files.

    Returns:
        Folder-based media sets sorted by folder path and file name.
    """
    return [
        MediaSet(
            source=source_name,
            mode="folder-set",
            set_path=folder_path,
            media_files=sorted(folder_media_files[folder_path], key=lambda path: path.name),
        )
        for folder_path in sorted(folder_media_files, key=lambda path: path.as_posix())
    ]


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
        return _build_i360_video_sets(
            source_name,
            [path for path in media_files if path.suffix.lower() in VIDEO_EXTS],
        )

    if source_key in {"mini", "m3m"}:
        groups = _source_media_groups(
            source.root,
            media_files,
            recursive_child_folders=source_key == "mini",
        )
        if source_key == "mini":
            return _build_mini_timestamp_sets(
                source_key,
                source_root=groups.source_root,
                child_media_files=groups.child_media_files,
                loose_media=groups.loose_media,
            )
        return _build_m3m_folder_sets(
            source_key,
            source_root=groups.source_root,
            child_media_files=groups.child_media_files,
            loose_media=groups.loose_media,
        )

    return _build_generic_folder_sets(source_name, _folder_media_files(media_files))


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
