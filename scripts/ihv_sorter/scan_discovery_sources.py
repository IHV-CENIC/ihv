"""Shared source-routing helpers for sorter media discovery."""

from __future__ import annotations

from pathlib import Path
import re

from ihv_sorter.models import MediaSet

IMAGE_EXTS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".heic",
    ".dng",
    ".tif",
    ".tiff",
}
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".insv", ".avi", ".mkv"}
MEDIA_EXTS = IMAGE_EXTS | VIDEO_EXTS
VID_KEY_RE = re.compile(r"^(VID_\d{8}_\d{6}_\d{2}_\d{3})", re.IGNORECASE)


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


def build_drone_source_sets(
    source_name: str,
    *,
    source_root: Path,
    child_media_files: dict[Path, list[Path]],
    loose_media: list[Path],
) -> list[MediaSet]:
    """Build ``m3m``/``mini`` sets from child folders plus loose source media.

    Args:
        source_name: Logical source label for the discovered media.
        source_root: Source root directory used for loose-media folder sets.
        child_media_files: Immediate child folders mapped to their discovered media files.
        loose_media: Media files found directly under ``source_root``.

    Returns:
        Media sets split into per-video i360 sets and folder-based image sets.
    """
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
    "VIDEO_EXTS",
    "build_drone_source_sets",
    "build_generic_folder_sets",
    "build_i360_video_sets",
    "canonical_i360_video_key",
]
