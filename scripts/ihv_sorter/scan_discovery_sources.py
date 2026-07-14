"""Shared source-routing helpers and media suffix ownership for sorter discovery."""

from __future__ import annotations

import re
from pathlib import Path

from ihv_sorter.models import MediaSet
from map.ingestion.dji_capture_keys import dji_capture_key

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
VID_KEY_RE = re.compile(r"^(VID_\d{8}_\d{6}_\d{2}_\d{3})", re.IGNORECASE)
MINI_TIMESTAMP_SET_MODE = "mini-timestamp-set"


def canonical_i360_video_key(name: str) -> str:
    """Return the canonical capture key for an Insta360 video name.

    Args:
        name: File name or path segment to normalize.

    Returns:
        Canonical ``VID_YYYYMMDD_HHMMSS_00_NNN`` key when the name matches the expected
        pattern, otherwise an empty string.
    """
    base = Path(name).stem
    match = VID_KEY_RE.match(base)
    if not match:
        return ""
    return match.group(1).upper()


def i360_lrv_proxy_names(name: str) -> tuple[str, ...]:
    """Return candidate LRV proxy names for an Insta360 INSV filename.

    Insta360 segment files can carry a trailing ``-NNN`` suffix while the matching
    low-resolution proxy is stored at the capture level without that suffix.  Keep the
    exact transformed name first for older exports that preserve the suffix, then add the
    canonical capture-level name used by current exports.
    """
    path = Path(name)
    if path.suffix.lower() != ".insv":
        return ()
    stem = path.stem
    if not stem.upper().startswith("VID_"):
        return ()

    exact = "LRV_" + stem[4:].replace("_00_", "_01_", 1) + ".lrv"
    canonical_key = canonical_i360_video_key(name)
    if not canonical_key:
        return (exact,)
    canonical = "LRV_" + canonical_key[4:].replace("_00_", "_01_", 1) + ".lrv"
    return tuple(dict.fromkeys((exact, canonical)))


def build_i360_video_sets(source_name: str, videos: list[Path]) -> list[MediaSet]:
    """Build i360 one-video-per-set records while preferring ``.insv`` duplicates.

    Args:
        source_name: Logical source label for the discovered media.
        videos: Candidate video files under the source.

    Returns:
        Media sets containing one preferred video per canonical i360 capture.
    """
    ordered_videos = sorted(
        videos,
        key=lambda path: (
            0 if path.suffix.lower() == ".insv" else 1,
            0 if path.name.upper().startswith("VID_") else 1,
            path.name,
        ),
    )

    chosen_by_key: dict[str, Path] = {}
    passthrough: list[Path] = []
    for video in ordered_videos:
        key = canonical_i360_video_key(video.name)
        if not key:
            passthrough.append(video)
            continue
        existing = chosen_by_key.get(key)
        if existing is None or (
            existing.suffix.lower() != ".insv" and video.suffix.lower() == ".insv"
        ):
            chosen_by_key[key] = video

    deduped_videos = sorted(chosen_by_key.values(), key=lambda path: path.name) + passthrough
    return [
        MediaSet(
            source=source_name,
            mode="i360-video-set",
            set_path=video,
            media_files=[video],
        )
        for video in deduped_videos
    ]


def _build_folder_drone_source_sets(
    source_name: str,
    *,
    source_root: Path,
    child_media_files: dict[Path, list[Path]],
    loose_media: list[Path],
) -> list[MediaSet]:
    """Build legacy drone sets from child folders plus loose source media."""
    sets: list[MediaSet] = []

    for child_path in sorted(child_media_files, key=lambda path: path.as_posix()):
        folder_media_files = sorted(child_media_files[child_path], key=lambda path: path.name)
        videos = [path for path in folder_media_files if path.suffix.lower() in VIDEO_EXTS]
        images = [path for path in folder_media_files if path.suffix.lower() in IMAGE_EXTS]

        sets.extend(
            MediaSet(
                source=source_name,
                mode="i360-video-set",
                set_path=video,
                media_files=[video],
            )
            for video in videos
        )
        if images:
            sets.append(
                MediaSet(
                    source=source_name,
                    mode="folder-set",
                    set_path=child_path,
                    media_files=images,
                )
            )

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
) -> tuple[dict[str, list[Path]], list[Path]]:
    """Split Mini files into timestamp-keyed groups and unmatched fallbacks."""
    groups: dict[str, list[Path]] = {}
    unmatched: list[Path] = []
    for media_file in sorted(media_files, key=lambda path: path.name.lower()):
        key = dji_capture_key(media_file.name)
        if key:
            groups.setdefault(key, []).append(media_file)
        else:
            unmatched.append(media_file)
    return groups, unmatched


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
        source_root: Source root directory used for loose-media fallback sets.
        child_media_files: Immediate child folders mapped to discovered media files.
        loose_media: Media files found directly under ``source_root``.

    Returns:
        Timestamp-keyed Mini media sets followed by legacy fallback sets for unmatched files.
    """
    sets: list[MediaSet] = []
    unmatched_child_media: dict[Path, list[Path]] = {}

    for child_path in sorted(child_media_files, key=lambda path: path.as_posix()):
        groups, unmatched = _partition_mini_timestamp_media(child_media_files[child_path])
        for key in sorted(groups):
            sets.append(
                MediaSet(
                    source=source_name,
                    mode=MINI_TIMESTAMP_SET_MODE,
                    set_path=child_path / key,
                    media_files=groups[key],
                )
            )
        if unmatched:
            unmatched_child_media[child_path] = unmatched

    loose_groups, unmatched_loose = _partition_mini_timestamp_media(loose_media)
    for key in sorted(loose_groups):
        sets.append(
            MediaSet(
                source=source_name,
                mode=MINI_TIMESTAMP_SET_MODE,
                set_path=source_root / key,
                media_files=loose_groups[key],
            )
        )

    sets.extend(
        _build_folder_drone_source_sets(
            source_name,
            source_root=source_root,
            child_media_files=unmatched_child_media,
            loose_media=unmatched_loose,
        )
    )
    return sets


def build_drone_source_sets(
    source_name: str,
    *,
    source_root: Path,
    child_media_files: dict[Path, list[Path]],
    loose_media: list[Path],
) -> list[MediaSet]:
    """Build ``m3m``/``mini`` sets from the source-specific set boundary.

    Mini sources are split by matching DJI capture timestamp/index tokens because one
    folder can contain multiple video sets. Other drone sources retain folder-based set
    semantics.

    Args:
        source_name: Logical source label for the discovered media.
        source_root: Source root directory used for loose-media folder sets.
        child_media_files: Immediate child folders mapped to their discovered media files.
        loose_media: Media files found directly under ``source_root``.

    Returns:
        Media sets in deterministic source and filename order.
    """
    if source_name.lower() == "mini":
        return build_mini_timestamp_sets(
            source_name,
            source_root=source_root,
            child_media_files=child_media_files,
            loose_media=loose_media,
        )

    return _build_folder_drone_source_sets(
        source_name,
        source_root=source_root,
        child_media_files=child_media_files,
        loose_media=loose_media,
    )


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
    "build_drone_source_sets",
    "build_generic_folder_sets",
    "build_i360_video_sets",
    "build_mini_timestamp_sets",
    "canonical_i360_video_key",
    "i360_lrv_proxy_names",
]
