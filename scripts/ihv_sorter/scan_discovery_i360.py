"""Insta360 capture grouping and LRV proxy naming for sorter discovery."""

from __future__ import annotations

import re
from pathlib import Path

from scripts.ihv_sorter.models import MediaSet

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


def i360_lrv_proxy_names(name: str) -> tuple[str, ...]:
    """Return candidate LRV proxy names for an Insta360 INSV filename.

    Insta360 segment files can carry a trailing ``-NNN`` suffix while the matching
    low-resolution proxy is stored at the capture level without that suffix. Keep the exact
    transformed name first for older exports that preserve the suffix, then add the canonical
    capture-level name used by current exports.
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


__all__ = [
    "build_i360_video_sets",
    "canonical_i360_video_key",
    "i360_lrv_proxy_names",
]
