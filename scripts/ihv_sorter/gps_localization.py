"""Read GPS sidecar points for local and S3-backed sorter media.

S3 key construction, downloads, and temporary media staging live in
``s3_media_localization``; this module owns only the sidecar-point lookup and parsing policy.
"""

from __future__ import annotations

from pathlib import Path

from scripts.ihv_sorter.gps_sidecar import (
    SIDECAR_POINT_EXTS,
    extract_sidecar_points,
    parse_folder_sidecar_points,
)
from scripts.ihv_sorter.gps_sidecar_parsing import parse_points_file
from scripts.ihv_sorter.models import S3Context
from scripts.ihv_sorter.s3_media_localization import (
    cleanup_local_temp_path as _cleanup_local_temp_path,
    rel_posix_from_virtual as _rel_posix_from_virtual,
    s3_download_rel as _s3_download_rel,
    s3_key_from_rel as _s3_key_from_rel,
)


def first_file_gps_point(
    media_file: Path,
    *,
    s3ctx: S3Context | None,
) -> tuple[float, float] | None:
    """Extract the first GPS point from a media file's per-file sidecar.

    Checks supported sidecar extensions in order. Returns the first GPS
    point found, or ``None`` when no sidecar yields parseable GPS data.
    Does not invoke exiftool.

    Args:
        media_file: Path to the media file (local path or virtual path for S3
            runs).
        s3ctx: Optional S3 context for remote media.

    Returns:
        The first ``(lon, lat)`` point from the sidecar, or ``None``.
    """
    if s3ctx is None:
        points = extract_sidecar_points(media_file)
        return points[0] if points else None

    rel = _rel_posix_from_virtual(media_file, s3ctx.virtual_root)
    stem = media_file.stem
    parent_rel = str(Path(rel).parent)

    for ext in (".srt", ".csv", ".gpx"):
        for candidate_ext in (ext, ext.upper()):
            sidecar_rel = (Path(parent_rel) / f"{stem}{candidate_ext}").as_posix()
            if _s3_key_from_rel(s3ctx.prefix, sidecar_rel) not in s3ctx.key_set:
                continue
            local_path = _s3_download_rel(s3ctx, sidecar_rel)
            try:
                points = parse_points_file(local_path)
                if points:
                    return points[0]
            finally:
                _cleanup_local_temp_path(s3ctx.temp_root, local_path)

    return None


def folder_sidecar_rel_paths(
    s3ctx: S3Context,
    virtual_folder: Path,
) -> list[str]:
    """Collect supported folder-sidecar relative paths for one S3-backed folder.

    Args:
        s3ctx: S3 context describing the source bucket and temp root.
        virtual_folder: Folder path in the virtual tree.

    Returns:
        Relative object paths for supported sidecar files in the folder.
    """
    folder_rel = _rel_posix_from_virtual(virtual_folder, s3ctx.virtual_root).strip("/")
    folder_prefix = f"{folder_rel}/" if folder_rel else ""

    candidates: list[str] = []
    for key in s3ctx.keys:
        if s3ctx.prefix and key.startswith(f"{s3ctx.prefix}/"):
            rel = key[len(s3ctx.prefix) + 1 :]
        else:
            rel = key
        if folder_prefix and not rel.startswith(folder_prefix):
            continue
        tail = rel[len(folder_prefix) :] if folder_prefix else rel
        if "/" in tail:
            continue
        if Path(tail).suffix.lower() in SIDECAR_POINT_EXTS:
            candidates.append(rel)
    return candidates


def parse_folder_sidecar_points_s3(
    s3ctx: S3Context,
    virtual_folder: Path,
) -> list[tuple[float, float]]:
    """Parse folder-sidecar GPS points from media that lives in S3.

    Args:
        s3ctx: S3 context describing the source bucket and temp root.
        virtual_folder: Folder path in the virtual tree.

    Returns:
        Parsed longitude/latitude points from the first usable sidecar file, or an empty list.
    """

    def parse_candidate(rel_posix: str) -> list[tuple[float, float]]:
        """Download one S3 sidecar candidate and parse its GPS points."""
        local_path = _s3_download_rel(s3ctx, rel_posix)
        try:
            return parse_points_file(local_path)
        finally:
            _cleanup_local_temp_path(s3ctx.temp_root, local_path)

    return parse_folder_sidecar_points(
        virtual_folder,
        candidates=folder_sidecar_rel_paths(s3ctx, virtual_folder),
        parse_candidate=parse_candidate,
    )


__all__ = [
    "first_file_gps_point",
    "parse_folder_sidecar_points_s3",
]
