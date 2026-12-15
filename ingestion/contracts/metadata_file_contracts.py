"""Define metadata-report file types, loader typing, and role policy."""

from __future__ import annotations

from collections.abc import (
    Callable as _Callable,
    Collection as _Collection,
    Mapping as _Mapping,
)
from pathlib import Path as _Path
from typing import Any as _Any


# Capture kinds by suffix. The intake classifier, the report media kind, and the extractor
# plan all read these sets.
I360_EXTENSIONS = frozenset({".insv", ".lrv"})
VIDEO_EXTENSIONS = frozenset({".lrf", ".m4v", ".mov", ".mp4"})
IMAGE_EXTENSIONS = frozenset(
    {".arw", ".dng", ".heic", ".heif", ".hif", ".jpeg", ".jpg", ".png"}
)
RASTER_EXTENSIONS = frozenset({".tif", ".tiff"})
# Report media is each capture kind and the `.ply` point cloud. The DJI `.lrf` proxy is
# media only where a caller adds it, as unsorted intake does.
MEDIA_EXTENSIONS = (
    I360_EXTENSIONS
    | (VIDEO_EXTENSIONS - {".lrf"})
    | IMAGE_EXTENSIONS
    | RASTER_EXTENSIONS
    | {".ply"}
)
SIDECAR_EXTENSIONS = {
    ".csv",
    ".db",
    ".gpx",
    ".json",
    ".mrk",
    ".nav",
    ".obs",
    ".srt",
    ".txt",
    ".xml",
    ".xmp",
}
TEXT_SIDECAR_EXTENSIONS = {".csv", ".gpx", ".json", ".srt", ".txt", ".xml", ".xmp"}
PRIMARY_MEDIA_KINDS = frozenset({"image", "raster", "video"})

SidecarLoader = _Callable[[str, str, str | None, int], str | None]


def extension(path: str) -> str:
    """Return the normalized filename extension for a path.

    Args:
        path: File path or object key to inspect.

    Returns:
        The lowercased final suffix, including its leading period.
    """

    return _Path(path).suffix.lower()


def file_role(
    ext: str,
    *,
    extra_media_extensions: _Collection[str] = (),
    extra_sidecar_extensions: _Collection[str] = (),
) -> str:
    """Classify a file extension as media, sidecar, or other.

    Args:
        ext: Normalized filename extension.
        extra_media_extensions: Caller-specific extensions treated as media.
        extra_sidecar_extensions: Caller-specific extensions treated as sidecars.

    Returns:
        ``"media"``, ``"sidecar"``, or ``"other"``.
    """

    if ext in MEDIA_EXTENSIONS or ext in extra_media_extensions:
        return "media"
    if ext in SIDECAR_EXTENSIONS or ext in extra_sidecar_extensions:
        return "sidecar"
    return "other"


def media_kind(
    ext: str,
    *,
    extra_video_extensions: _Collection[str] = (),
) -> str:
    """Map a file extension to the higher-level media kind used in reports.

    Args:
        ext: Normalized filename extension.
        extra_video_extensions: Caller-specific extensions treated as video.

    Returns:
        The canonical ``video``, ``image``, ``raster``, ``point_cloud``, or ``metadata`` kind.
    """

    if ext in I360_EXTENSIONS or ext in VIDEO_EXTENSIONS or ext in extra_video_extensions:
        return "video"
    if ext in IMAGE_EXTENSIONS:
        return "image"
    if ext in RASTER_EXTENSIONS:
        return "raster"
    if ext == ".ply":
        return "point_cloud"
    return "metadata"


def is_primary_media_file(file_record: _Mapping[str, _Any]) -> bool:
    """Return whether a report file record is captured media rather than a sidecar.

    Args:
        file_record: Report file entry carrying ``role`` and ``media_kind`` fields.

    Returns:
        ``True`` when the entry is not a sidecar and its media kind is one of
        :data:`PRIMARY_MEDIA_KINDS`.
    """

    if str(file_record.get("role") or "") == "sidecar":
        return False
    return str(file_record.get("media_kind") or "") in PRIMARY_MEDIA_KINDS


__all__ = [
    "I360_EXTENSIONS",
    "IMAGE_EXTENSIONS",
    "MEDIA_EXTENSIONS",
    "PRIMARY_MEDIA_KINDS",
    "RASTER_EXTENSIONS",
    "SIDECAR_EXTENSIONS",
    "TEXT_SIDECAR_EXTENSIONS",
    "VIDEO_EXTENSIONS",
    "SidecarLoader",
    "extension",
    "file_role",
    "is_primary_media_file",
    "media_kind",
]
