"""Folder-sidecar and sampled-assignment projection helpers for sorter GPS assignment."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from .gps_assignment import assignment_for_point
from .gps_localization import parse_folder_sidecar_points_s3
from .gps_sampling import aligned_point_indices
from .gps_sidecar import parse_folder_sidecar_points
from .models import FileAssignment, MediaSet, S3Context


def load_folder_sidecar_points(
    media_set: MediaSet,
    *,
    s3ctx: S3Context | None,
) -> list[tuple[float, float]]:
    """Load folder-sidecar GPS points from local files or S3-backed media.

    Args:
        media_set: Folder-set metadata describing the media directory.
        s3ctx: Optional S3 context used to localize remote media.

    Returns:
        Parsed longitude/latitude points for the folder sidecar.
    """
    if s3ctx is None:
        return parse_folder_sidecar_points(media_set.set_path)
    return parse_folder_sidecar_points_s3(
        s3ctx,
        media_set.set_path,
    )


def expand_sampled_assignments(
    media_files: list[Path],
    sampled: dict[int, FileAssignment],
) -> list[FileAssignment]:
    """Project sparse sampled assignments onto all files by nearest sampled index.

    Args:
        media_files: Ordered list of media files in the set.
        sampled: Sparse assignments keyed by sampled file index.

    Returns:
        A full assignment list matching ``media_files``.
    """

    sorted_idxs = sorted(sampled.keys())
    if not sorted_idxs:
        return []

    out: list[FileAssignment] = []
    for idx, media_file in enumerate(media_files):
        nearest = min(sorted_idxs, key=lambda sampled_idx: abs(sampled_idx - idx))
        base = sampled[nearest]
        derived_from_file = media_files[nearest].name if idx != nearest else ""
        out.append(
            FileAssignment(
                file_name=media_file.name,
                dominant_block=base.dominant_block,
                point_count=base.point_count if idx == nearest else 0,
                block_counts=Counter(base.block_counts),
                point_blocks=list(base.point_blocks),
                derived_from_file=derived_from_file,
                nearest_block=base.nearest_block,
                nearest_block_dist_m=base.nearest_block_dist_m,
                gps_warnings=list(base.gps_warnings),
            )
        )

    return out


def assign_folder_files_from_sidecar(
    media_files: list[Path],
    sidecar_points: list[tuple[float, float]],
    block_polygons: dict[str, list[list[tuple[float, float]]]],
    block_bounds: dict[str, list[tuple[float, float, float, float]]] | None = None,
) -> list[FileAssignment]:
    """Assign folder files by aligning them with shared sidecar GPS points.

    Args:
        media_files: Ordered media files within the folder set.
        sidecar_points: GPS points parsed from the folder sidecar.
        block_polygons: Parsed block polygons keyed by block name.
        block_bounds: Optional bounding boxes for coarse block filtering.

    Returns:
        A list of file assignments aligned to ``media_files``.
    """

    if not media_files or not sidecar_points:
        return []

    assignments: list[FileAssignment] = []
    point_indices = aligned_point_indices(len(sidecar_points), len(media_files))
    for media_file, point_index in zip(media_files, point_indices, strict=False):
        lon, lat = sidecar_points[point_index]
        assignments.append(
            assignment_for_point(
                media_file.name,
                lon,
                lat,
                block_polygons,
                block_bounds=block_bounds,
            )
        )
    return assignments


__all__ = [
    "assign_folder_files_from_sidecar",
    "expand_sampled_assignments",
    "load_folder_sidecar_points",
]
