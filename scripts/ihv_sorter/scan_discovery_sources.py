"""Mini, M3M, and generic source-routing helpers for sorter discovery."""

from __future__ import annotations

from pathlib import Path

from scripts.ihv_sorter.models import MediaSet
from scripts.ihv_sorter.dji_capture_keys import dji_capture_key

IMAGE_EXTS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".heic",
    ".dng",
    ".tif",
    ".tiff",
}
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".insv", ".avi", ".mkv", ".lrf"}
MEDIA_EXTS = IMAGE_EXTS | VIDEO_EXTS
MINI_TIMESTAMP_SET_MODE = "mini-timestamp-set"


def build_m3m_folder_sets(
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


def build_mini_timestamp_sets(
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


def build_generic_folder_sets(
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


__all__ = [
    "IMAGE_EXTS",
    "MEDIA_EXTS",
    "MINI_TIMESTAMP_SET_MODE",
    "VIDEO_EXTS",
    "build_generic_folder_sets",
    "build_m3m_folder_sets",
    "build_mini_timestamp_sets",
]
