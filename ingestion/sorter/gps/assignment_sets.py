"""Set-level GPS assignment helpers for the unsorted-media sorter.

These helpers orchestrate folder-sidecar loading, metadata sampling, and
progress updates around the per-file assignment primitives in ``assignment.py``.
Sidecar alignment and sampled-assignment projection are private to this owner.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from ingestion.gps.gps_sampling import aligned_point_indices, evenly_spaced_indices
from ingestion.sorter.gps.assignment import assign_media_file_to_block, assignment_for_point
from ingestion.sorter.gps.localization import parse_folder_sidecar_points_s3
from ingestion.sorter.gps.sidecar import parse_folder_sidecar_points
from ingestion.sorter.models import FileAssignment, MediaSet, S3Context
from ingestion.spatial.blocks.hit_summaries import UNKNOWN_BLOCK


@dataclass(frozen=True)
class GpsAssignmentSettings:
    """Shared GPS assignment configuration for one sorter run.

    Attributes:
        s3ctx: Optional S3 context used to localize remote media.
        block_polygons: Parsed block polygons keyed by block name.
        use_exiftool: Whether sampled metadata extraction may call exiftool.
        exiftool_cmd: ExifTool command or path to use for metadata sampling.
        sample_every: ExifTool sampling interval.
        max_points: Maximum number of metadata points to collect.
        block_bounds: Optional precomputed polygon bounds for faster point lookup.
        folder_density: Number of folder-set metadata samples when no sidecar is available.
        force_sidecar_and_metadata: Whether sampled metadata may overlay sidecar assignments.
    """

    s3ctx: S3Context | None
    block_polygons: dict[str, list[list[tuple[float, float]]]]
    use_exiftool: bool
    exiftool_cmd: str
    sample_every: int
    max_points: int
    block_bounds: dict[str, list[tuple[float, float, float, float]]] | None
    folder_density: int
    force_sidecar_and_metadata: bool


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


def _load_folder_sidecar_points(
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


def _expand_sampled_assignments(
    media_files: list[Path],
    sampled: dict[int, FileAssignment],
) -> list[FileAssignment]:
    """Project sparse sampled assignments onto all files by nearest sampled index.

    Args:
        media_files: Ordered list of media files in the set.
        sampled: Sparse assignments keyed by sampled file index.

    Returns:
        A full assignment list matching ``media_files`` when samples exist, otherwise
        an empty list.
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


def _assign_folder_files_from_sidecar(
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


def assign_folder_media_set(
    media_set: MediaSet,
    *,
    media_files: list[Path],
    settings: GpsAssignmentSettings,
    progress: ProgressTracker,
) -> list[FileAssignment]:
    """Assign every file in a folder set using sidecars or sampled metadata.

    Args:
        media_set: Folder-set metadata for the current media group.
        media_files: Ordered media files in the folder set.
        settings: Shared GPS assignment configuration for the run.
        progress: Progress reporter for orchestration updates.

    Returns:
        A list of file assignments for the folder set.
    """
    if settings.s3ctx is not None:
        progress.write(
            status="running",
            phase="loading_sidecar_points",
            message="loading folder sidecar GPS",
        )

    sidecar_points = _load_folder_sidecar_points(media_set, s3ctx=settings.s3ctx)
    use_sidecar = len(sidecar_points) > 0

    assignments: list[FileAssignment] = []
    if use_sidecar:
        assignments = _assign_folder_files_from_sidecar(
            media_files,
            sidecar_points,
            settings.block_polygons,
            block_bounds=settings.block_bounds,
        )

    metadata_sample_indices: list[int] = []
    if (not use_sidecar) or settings.force_sidecar_and_metadata:
        metadata_sample_indices = evenly_spaced_indices(
            len(media_files),
            max(1, settings.folder_density),
        )
    sampled = _sampled_metadata_assignments(
        media_files,
        metadata_sample_indices,
        settings=settings,
        progress=progress,
    )

    if not use_sidecar:
        return _expand_sampled_assignments(media_files, sampled)
    for index, metadata_assignment in sampled.items():
        if _improves_sidecar(metadata_assignment):
            assignments[index] = metadata_assignment
    return assignments


def _sampled_metadata_assignments(
    media_files: list[Path],
    sample_indices: list[int],
    *,
    settings: GpsAssignmentSettings,
    progress: ProgressTracker,
) -> dict[int, FileAssignment]:
    """Read embedded GPS for the sampled files only.

    Reading every file in a large folder set is far more expensive than the sample, so
    the caller decides how many files to sample and this reads exactly those.

    Args:
        media_files: Ordered media files in the folder set.
        sample_indices: Positions to read, which may be empty.
        settings: Shared GPS assignment configuration for the run.
        progress: Progress reporter for orchestration updates.

    Returns:
        The assignment read for each sampled position, keyed by that position.
    """

    sampled: dict[int, FileAssignment] = {}
    for index in sample_indices:
        media_file = media_files[index]
        progress.current_file = media_file.name
        progress.write(
            status="running",
            phase="analyzing_file",
            message="extracting sampled GPS metadata",
        )
        sampled[index] = assign_media_file_to_block(
            media_file,
            s3ctx=settings.s3ctx,
            block_polygons=settings.block_polygons,
            use_exiftool=settings.use_exiftool,
            exiftool_cmd=settings.exiftool_cmd,
            sample_every=settings.sample_every,
            max_points=settings.max_points,
            block_bounds=settings.block_bounds,
        )
    return sampled


def _improves_sidecar(assignment: FileAssignment) -> bool:
    """Report whether a sampled metadata read beats the sidecar value for that file.

    A read that resolved a block, or that found any GPS points at all, is more specific
    than the sidecar's interpolated value. A read that found neither is not, so the
    sidecar value stays.

    Args:
        assignment: Assignment read from the file's embedded metadata.

    Returns:
        True when the metadata assignment should replace the sidecar one.
    """

    return assignment.dominant_block != UNKNOWN_BLOCK or assignment.point_count > 0


def assign_non_folder_media_set(
    media_files: list[Path],
    *,
    settings: GpsAssignmentSettings,
    progress: ProgressTracker,
) -> list[FileAssignment]:
    """Assign every file in a non-folder media set.

    Args:
        media_files: Ordered media files in the set.
        settings: Shared GPS assignment configuration for the run.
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
                s3ctx=settings.s3ctx,
                block_polygons=settings.block_polygons,
                use_exiftool=settings.use_exiftool,
                exiftool_cmd=settings.exiftool_cmd,
                sample_every=settings.sample_every,
                max_points=settings.max_points,
                block_bounds=settings.block_bounds,
            )
        )
    return assignments


def assign_media_set(
    media_set: MediaSet,
    *,
    media_files: list[Path],
    settings: GpsAssignmentSettings,
    progress: ProgressTracker,
) -> list[FileAssignment]:
    """Assign the media set using the appropriate folder or non-folder strategy.

    Args:
        media_set: Media-set metadata describing the current source.
        media_files: Ordered media files in the set.
        settings: Shared GPS assignment configuration for the run.
        progress: Progress reporter for orchestration updates.

    Returns:
        A list of file assignments for the media set.
    """
    if media_set.mode == "folder-set":
        return assign_folder_media_set(
            media_set,
            media_files=media_files,
            settings=settings,
            progress=progress,
        )

    return assign_non_folder_media_set(
        media_files,
        settings=settings,
        progress=progress,
    )


__all__ = [
    "GpsAssignmentSettings",
    "ProgressTracker",
    "assign_folder_media_set",
    "assign_media_set",
    "assign_non_folder_media_set",
]
