"""Set-level GPS assignment helpers for the unsorted-media sorter.

These helpers orchestrate folder-sidecar loading, metadata sampling, and
progress updates around the per-file assignment primitives in
``gps_assignment.py``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from .gps_assignment import (
    assign_folder_files_from_sidecar,
    assign_media_file_to_block,
    expand_sampled_assignments,
)
from .kml_blocks import UNKNOWN_BLOCK
from .gps_localization import parse_folder_sidecar_points_s3
from .gps_parsing import evenly_spaced_indices
from .gps_sidecar import parse_folder_sidecar_points
from .models import FileAssignment, MediaSet, S3Context


class ProgressTracker(Protocol):
    """Protocol for reporting sorter progress during assignment runs.

    Attributes:
        current_file: Optional current media filename shown in progress updates.
    """

    current_file: str | None

    def write(
        self,
        *,
        status: str,
        phase: str,
        message: str | None = None,
    ) -> None:
        """Publish one sorter progress update.

        Args:
            status: High-level run status such as ``running`` or ``complete``.
            phase: Assignment phase label for the current update.
            message: Optional human-readable detail for the progress event.
        """

        ...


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


def assign_folder_media_set(
    media_set: MediaSet,
    *,
    media_files: list[Path],
    s3ctx: S3Context | None,
    block_polygons: dict[str, list[list[tuple[float, float]]]],
    use_exiftool: bool,
    exiftool_cmd: str,
    sample_every: int,
    max_points: int,
    block_bounds: dict[str, list[tuple[float, float, float, float]]] | None,
    folder_density: int,
    force_sidecar_and_metadata: bool,
    progress: ProgressTracker,
) -> list[FileAssignment]:
    """Assign every file in a folder set using sidecars or sampled metadata.

    Args:
        media_set: Folder-set metadata for the current media group.
        media_files: Ordered media files in the folder set.
        s3ctx: Optional S3 context used to localize remote media.
        block_polygons: Parsed block polygons keyed by block name.
        use_exiftool: Whether to sample additional points with exiftool.
        exiftool_cmd: Exiftool command to invoke when sampling metadata.
        sample_every: Exiftool sampling interval.
        max_points: Maximum number of metadata points to collect.
        block_bounds: Optional bounding boxes for coarse block filtering.
        folder_density: Number of metadata samples to take when no sidecar is used.
        force_sidecar_and_metadata: Whether to sample metadata even when a sidecar exists.
        progress: Progress reporter for orchestration updates.

    Returns:
        A list of file assignments for the folder set.
    """
    if s3ctx is not None:
        progress.write(
            status="running",
            phase="loading_sidecar_points",
            message="loading folder sidecar GPS",
        )

    sidecar_points = load_folder_sidecar_points(media_set, s3ctx=s3ctx)
    use_sidecar = len(sidecar_points) > 0

    if use_sidecar:
        assignments: list[FileAssignment] = assign_folder_files_from_sidecar(
            media_files,
            sidecar_points,
            block_polygons,
            block_bounds=block_bounds,
        )
    else:
        sampled: dict[int, FileAssignment] = {}

    metadata_sample_indices: list[int] = []
    if (not use_sidecar) or force_sidecar_and_metadata:
        metadata_sample_indices = evenly_spaced_indices(
            len(media_files),
            max(1, folder_density),
        )

    for idx in metadata_sample_indices:
        media_file = media_files[idx]
        progress.current_file = media_file.name
        progress.write(
            status="running",
            phase="analyzing_file",
            message="extracting sampled GPS metadata",
        )
        metadata_assignment = assign_media_file_to_block(
            media_file,
            s3ctx=s3ctx,
            block_polygons=block_polygons,
            use_exiftool=use_exiftool,
            exiftool_cmd=exiftool_cmd,
            sample_every=sample_every,
            max_points=max_points,
            block_bounds=block_bounds,
        )

        if use_sidecar:
            if (
                metadata_assignment.dominant_block != UNKNOWN_BLOCK
                or metadata_assignment.point_count > 0
            ):
                assignments[idx] = metadata_assignment
        else:
            sampled[idx] = metadata_assignment

    if not use_sidecar:
        return expand_sampled_assignments(media_files, sampled)
    return assignments


def assign_non_folder_media_set(
    media_files: list[Path],
    *,
    s3ctx: S3Context | None,
    block_polygons: dict[str, list[list[tuple[float, float]]]],
    use_exiftool: bool,
    exiftool_cmd: str,
    sample_every: int,
    max_points: int,
    block_bounds: dict[str, list[tuple[float, float, float, float]]] | None,
    progress: ProgressTracker,
) -> list[FileAssignment]:
    """Assign every file in a non-folder media set.

    Args:
        media_files: Ordered media files in the set.
        s3ctx: Optional S3 context used to localize remote media.
        block_polygons: Parsed block polygons keyed by block name.
        use_exiftool: Whether to sample additional points with exiftool.
        exiftool_cmd: Exiftool command to invoke when sampling metadata.
        sample_every: Exiftool sampling interval.
        max_points: Maximum number of metadata points to collect.
        block_bounds: Optional bounding boxes for coarse block filtering.
        progress: Progress reporter for orchestration updates.

    Returns:
        A list of file assignments for the non-folder media set.
    """
    assignments: list[FileAssignment] = []
    for media_file in media_files:
        progress.current_file = media_file.name
        progress.write(
            status="running",
            phase="analyzing_file",
            message="extracting GPS metadata",
        )
        assignments.append(
            assign_media_file_to_block(
                media_file,
                s3ctx=s3ctx,
                block_polygons=block_polygons,
                use_exiftool=use_exiftool,
                exiftool_cmd=exiftool_cmd,
                sample_every=sample_every,
                max_points=max_points,
                block_bounds=block_bounds,
            )
        )
    return assignments


def assign_media_set(
    media_set: MediaSet,
    *,
    media_files: list[Path],
    s3ctx: S3Context | None,
    block_polygons: dict[str, list[list[tuple[float, float]]]],
    use_exiftool: bool,
    exiftool_cmd: str,
    sample_every: int,
    max_points: int,
    block_bounds: dict[str, list[tuple[float, float, float, float]]] | None,
    folder_density: int,
    force_sidecar_and_metadata: bool,
    progress: ProgressTracker,
) -> list[FileAssignment]:
    """Assign the media set using the appropriate folder or non-folder strategy.

    Args:
        media_set: Media-set metadata describing the current source.
        media_files: Ordered media files in the set.
        s3ctx: Optional S3 context used to localize remote media.
        block_polygons: Parsed block polygons keyed by block name.
        use_exiftool: Whether to sample additional points with exiftool.
        exiftool_cmd: Exiftool command to invoke when sampling metadata.
        sample_every: Exiftool sampling interval.
        max_points: Maximum number of metadata points to collect.
        block_bounds: Optional bounding boxes for coarse block filtering.
        folder_density: Number of metadata samples to take when no sidecar is used.
        force_sidecar_and_metadata: Whether to sample metadata even when a sidecar exists.
        progress: Progress reporter for orchestration updates.

    Returns:
        A list of file assignments for the media set.
    """
    if media_set.mode == "folder-set":
        return assign_folder_media_set(
            media_set,
            media_files=media_files,
            s3ctx=s3ctx,
            block_polygons=block_polygons,
            use_exiftool=use_exiftool,
            exiftool_cmd=exiftool_cmd,
            sample_every=sample_every,
            max_points=max_points,
            block_bounds=block_bounds,
            folder_density=folder_density,
            force_sidecar_and_metadata=force_sidecar_and_metadata,
            progress=progress,
        )

    return assign_non_folder_media_set(
        media_files,
        s3ctx=s3ctx,
        block_polygons=block_polygons,
        use_exiftool=use_exiftool,
        exiftool_cmd=exiftool_cmd,
        sample_every=sample_every,
        max_points=max_points,
        block_bounds=block_bounds,
        progress=progress,
    )


__all__ = [
    "ProgressTracker",
    "assign_folder_media_set",
    "assign_media_set",
    "assign_non_folder_media_set",
    "load_folder_sidecar_points",
]
