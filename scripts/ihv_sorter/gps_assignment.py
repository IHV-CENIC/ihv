"""GPS assignment and S3 localization helpers for the sorter.

The module assigns media files and folder sets to blocks by combining parsed GPS points,
optional exiftool samples, and S3-backed localization helpers.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from ihv_sorter.media_analysis import analyze_localized_media_file
from ihv_sorter.kml_blocks import (
    UNKNOWN_BLOCK,
    blocks_for_point,
    count_point_block_hits,
    nearest_block_across_points,
    nearest_block_for_point,
    ranked_block_counts,
)
from ihv_sorter.gps_localization import ensure_s3_media_local
from ihv_sorter.gps_exiftool import exiftool_points
from ihv_sorter.gps_parsing import aligned_point_indices, sample_points_at_percent_intervals
from ihv_sorter.gps_sidecar import (
    extract_sidecar_points_with_diagnostics,
)
from ihv_sorter.models import FileAssignment, S3Context
from ihv_sorter.scan_discovery_sources import VIDEO_EXTS


def _unknown_block_assignment(
    *,
    file_name: str,
    point_count: int,
    block_counts: Counter[str] | None = None,
    point_blocks: list[str] | None = None,
    nearest_block: tuple[str, float] | None = None,
    gps_point: tuple[float, float] | None = None,
    gps_warnings: list[str] | None = None,
) -> FileAssignment:
    """Build an assignment for GPS evidence outside known block polygons.

    Args:
        file_name: Source media file name.
        point_count: Number of GPS points considered.
        block_counts: Existing per-block counts to preserve when available.
        point_blocks: Per-point display labels; ``None`` means one unknown point.
        nearest_block: Optional nearest block and distance.
        gps_point: Optional representative longitude/latitude point.
        gps_warnings: GPS quality warnings to carry into reports.

    Returns:
        A ``FileAssignment`` whose dominant block is ``UNKNOWN_BLOCK``.
    """
    return FileAssignment(
        file_name=file_name,
        dominant_block=UNKNOWN_BLOCK,
        point_count=point_count,
        block_counts=block_counts if block_counts is not None else Counter(),
        point_blocks=point_blocks if point_blocks is not None else [UNKNOWN_BLOCK],
        nearest_block=nearest_block[0] if nearest_block else None,
        nearest_block_dist_m=nearest_block[1] if nearest_block else None,
        gps_point=gps_point,
        gps_warnings=list(gps_warnings or []),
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
    sidecar_extraction = extract_sidecar_points_with_diagnostics(media_file)
    warnings = list(sidecar_extraction.warnings)
    points = list(sidecar_extraction.points)
    if use_exiftool and not points:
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

    point_hits = count_point_block_hits(
        points,
        block_polygons,
        block_bounds=block_bounds,
        block_lookup=blocks_for_point,
    )
    block_counts = point_hits.block_counts
    point_blocks = point_hits.point_blocks

    if not block_counts:
        nearest = nearest_block_across_points(points, block_polygons)
        return _unknown_block_assignment(
            file_name=media_file.name,
            point_count=len(points),
            block_counts=block_counts,
            point_blocks=point_blocks,
            nearest_block=nearest,
            gps_warnings=warnings,
        )

    dominant = ranked_block_counts(block_counts)[0][0]
    return FileAssignment(
        file_name=media_file.name,
        dominant_block=dominant,
        point_count=len(points),
        block_counts=block_counts,
        point_blocks=point_blocks,
        gps_warnings=warnings,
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
        block = hits[0]
        return FileAssignment(
            file_name=file_name,
            dominant_block=block,
            point_count=1,
            block_counts=Counter({block: 1}),
            point_blocks=[block],
            gps_point=(lon, lat),
        )

    nearest = nearest_block_for_point(lon, lat, block_polygons)
    return _unknown_block_assignment(
        file_name=file_name,
        point_count=1,
        nearest_block=nearest,
        gps_point=(lon, lat),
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

    def analyze_local_file(analysis_media_file: Path) -> FileAssignment:
        """Assign a locally available media file to a block polygon."""
        return assign_file_to_block(
            analysis_media_file,
            block_polygons,
            use_exiftool=use_exiftool,
            exiftool_cmd=exiftool_cmd,
            sample_every=sample_every,
            max_points=max_points,
            block_bounds=block_bounds,
        )

    return analyze_localized_media_file(
        media_file,
        s3ctx=s3ctx,
        analyze_local_file=analyze_local_file,
        ensure_s3_media_local=ensure_s3_media_local,
    )
