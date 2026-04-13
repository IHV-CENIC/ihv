"""GPS assignment and S3 localization helpers for the sorter.

The module assigns media files and folder sets to blocks by combining parsed GPS points,
optional exiftool samples, and S3-backed localization helpers.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Protocol, TypeVar

from ihv_sorter import gps_localization as LOCALIZATION
from ihv_sorter.gps_parsing import (
    VIDEO_EXTS,
    aligned_point_indices,
    blocks_for_point,
    evenly_spaced_indices,
    exiftool_points,
    extract_sidecar_points,
    parse_folder_sidecar_points,
    sample_points_at_percent_intervals,
)
from ihv_sorter.models import FileAssignment, MediaSet, S3Context


class ProgressTracker(Protocol):
    """Protocol for reporting sorter progress during assignment runs."""

    current_file: str | None

    def write(
        self,
        *,
        status: str,
        phase: str,
        message: str | None = None,
    ) -> None: ...


T = TypeVar("T")


def _dispatch_s3_context(
    s3ctx: S3Context | None,
    s3_handler: Callable[[S3Context], T],
    local_handler: Callable[[], T],
) -> T:
    """Dispatch between S3-backed and local execution paths.

    Args:
        s3ctx: Active S3 context, if the media set is backed by S3.
        s3_handler: Handler to call when S3 context is available.
        local_handler: Handler to call for local-only execution.

    Returns:
        The result returned by the selected handler.
    """
    if s3ctx is not None:
        return s3_handler(s3ctx)
    return local_handler()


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
        inferred_from = media_files[nearest].name if idx != nearest else ""
        out.append(
            FileAssignment(
                file_name=media_file.name,
                dominant_block=base.dominant_block,
                point_count=base.point_count if idx == nearest else 0,
                block_counts=Counter(base.block_counts),
                point_blocks=list(base.point_blocks),
                inferred_from=inferred_from,
            )
        )

    return out


def assign_file_to_block(
    media_file: Path,
    block_polygons: dict[str, list[list[tuple[float, float]]]],
    use_exiftool: bool,
    exiftool_cmd: str,
    sample_every: int,
    max_points: int,
    block_bounds: dict[str, list[tuple[float, float, float, float]]] | None = None,
) -> FileAssignment:
    """Assign one media file to the dominant block inferred from its GPS points.

    Args:
        media_file: Media file to analyze.
        block_polygons: Parsed block polygons keyed by block name.
        use_exiftool: Whether to sample additional points with exiftool.
        exiftool_cmd: Exiftool command to invoke when sampling metadata.
        sample_every: Exiftool sampling interval.
        max_points: Maximum number of metadata points to collect.
        block_bounds: Optional bounding boxes for coarse block filtering.

    Returns:
        The inferred file assignment.
    """
    points = extract_sidecar_points(media_file)
    if use_exiftool:
        points.extend(
            exiftool_points(
                exiftool_cmd,
                media_file,
                sample_every=sample_every,
                max_points=max_points,
            )
        )

    if media_file.suffix.lower() in VIDEO_EXTS and points:
        points = sample_points_at_percent_intervals(points, interval_percent=10)

    block_counts: Counter[str] = Counter()
    point_blocks: list[str] = []
    for lon, lat in points:
        hits = blocks_for_point(lon, lat, block_polygons, block_bounds=block_bounds)
        if not hits:
            point_blocks.append("UNKNOWN")
            continue
        hits_sorted = sorted(hits)
        point_blocks.append(hits_sorted[0])
        for block in hits_sorted:
            block_counts[block] += 1

    if not block_counts:
        return FileAssignment(
            file_name=media_file.name,
            dominant_block="UNKNOWN",
            point_count=len(points),
            block_counts=block_counts,
            point_blocks=point_blocks,
        )

    dominant = sorted(block_counts.items(), key=lambda item: (-item[1], item[0]))[0][0]
    return FileAssignment(
        file_name=media_file.name,
        dominant_block=dominant,
        point_count=len(points),
        block_counts=block_counts,
        point_blocks=point_blocks,
    )


def assignment_for_point(
    file_name: str,
    lon: float,
    lat: float,
    block_polygons: dict[str, list[list[tuple[float, float]]]],
    block_bounds: dict[str, list[tuple[float, float, float, float]]] | None = None,
) -> FileAssignment:
    """Build a file assignment from a single GPS coordinate.

    Args:
        file_name: Source file name.
        lon: Longitude value.
        lat: Latitude value.
        block_polygons: Parsed block polygons keyed by block name.
        block_bounds: Optional bounding boxes for coarse block filtering.

    Returns:
        The inferred file assignment for the point.
    """
    hits = blocks_for_point(lon, lat, block_polygons, block_bounds=block_bounds)
    if hits:
        block = sorted(hits)[0]
        return FileAssignment(
            file_name=file_name,
            dominant_block=block,
            point_count=1,
            block_counts=Counter({block: 1}),
            point_blocks=[block],
        )

    return FileAssignment(
        file_name=file_name,
        dominant_block="UNKNOWN",
        point_count=1,
        block_counts=Counter(),
        point_blocks=["UNKNOWN"],
    )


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


def assign_media_file_to_block(
    media_file: Path,
    *,
    s3ctx: S3Context | None,
    block_polygons: dict[str, list[list[tuple[float, float]]]],
    use_exiftool: bool,
    exiftool_cmd: str,
    sample_every: int,
    max_points: int,
    block_bounds: dict[str, list[tuple[float, float, float, float]]] | None = None,
) -> FileAssignment:
    """Assign one media file, local or S3-backed, to the dominant block.

    Args:
        media_file: Media file to analyze.
        s3ctx: Optional S3 context used to localize remote media.
        block_polygons: Parsed block polygons keyed by block name.
        use_exiftool: Whether to sample additional points with exiftool.
        exiftool_cmd: Exiftool command to invoke when sampling metadata.
        sample_every: Exiftool sampling interval.
        max_points: Maximum number of metadata points to collect.
        block_bounds: Optional bounding boxes for coarse block filtering.

    Returns:
        The inferred file assignment.
    """

    def assign_with_media_file(analysis_media_file: Path) -> FileAssignment:
        return assign_file_to_block(
            analysis_media_file,
            block_polygons,
            use_exiftool=use_exiftool,
            exiftool_cmd=exiftool_cmd,
            sample_every=sample_every,
            max_points=max_points,
            block_bounds=block_bounds,
        )

    def assign_with_s3_context(active_s3ctx: S3Context) -> FileAssignment:
        with LOCALIZATION.ensure_s3_media_local(
            active_s3ctx,
            media_file,
        ) as analysis_media_file:
            return assign_with_media_file(analysis_media_file)

    return _dispatch_s3_context(
        s3ctx,
        assign_with_s3_context,
        lambda: assign_with_media_file(media_file),
    )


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
    return _dispatch_s3_context(
        s3ctx,
        lambda active_s3ctx: LOCALIZATION.parse_folder_sidecar_points_s3(
            active_s3ctx,
            media_set.set_path,
        ),
        lambda: parse_folder_sidecar_points(media_set.set_path),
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
                metadata_assignment.dominant_block != "UNKNOWN"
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
    "assign_file_to_block",
    "assign_folder_files_from_sidecar",
    "assign_folder_media_set",
    "assign_media_file_to_block",
    "assign_media_set",
    "assign_non_folder_media_set",
    "assignment_for_point",
    "expand_sampled_assignments",
    "load_folder_sidecar_points",
]
