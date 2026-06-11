"""Orchestration helpers for the unsorted-media sorter entrypoint.

The helpers in this module connect discovery, GPS assignment, date resolution, and report
writing into the end-to-end sorter workflow.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ihv_sorter import gps_assignment_sets as GPS_ASSIGNMENT
from ihv_sorter import gps_localization as GPS_LOCALIZATION
from ihv_sorter import reporting_io as REPORTING_IO
from ihv_sorter import runtime as RUNTIME
from ihv_sorter import scan_discovery as SCAN_DISCOVERY
from ihv_sorter import set_reuse as SET_REUSE
from ihv_sorter import set_reports as SET_REPORTS
from ihv_sorter.models import MediaSet, S3Context
from ihv_sorter.orchestration_support import (
    SorterProgressTracker,
    load_block_context,
    prepare_sorter_inventory,
    write_final_sorter_outputs,
)
from ihv_sorter.set_date_resolution import (
    build_set_date_info,
    load_media_metadata_cache as _load_media_metadata_cache,
)

load_media_metadata_cache = _load_media_metadata_cache
count_reused_set_reports = SET_REUSE.count_reused_set_reports


def discover_media_sets_for_source(
    unsorted_root: Path,
    *,
    s3ctx: S3Context | None,
    max_sets: int,
    include_sources: set[str],
) -> list[MediaSet]:
    """Discover media sets from either S3 or the local filesystem.

    Args:
        unsorted_root: Root directory for unsorted media.
        s3ctx: Optional S3 context for remote discovery.
        max_sets: Maximum number of sets to return.
        include_sources: Source names to include.

    Returns:
        The discovered media sets.
    """
    if s3ctx is not None:
        return SCAN_DISCOVERY.discover_sets_from_s3(
            s3ctx,
            max_sets=max(0, max_sets),
            include_sources=include_sources,
        )
    return SCAN_DISCOVERY.discover_sets(
        unsorted_root,
        max_sets=max(0, max_sets),
        include_sources=include_sources,
    )


def media_files_for_analysis(
    media_set: MediaSet,
    *,
    max_files_per_set: int,
) -> list[Path]:
    """Select the media files to analyze for one set.

    Args:
        media_set: Media set to sample.
        max_files_per_set: Maximum files to analyze from the set.

    Returns:
        The media files selected for analysis.
    """
    if max_files_per_set <= 0:
        return media_set.media_files
    return media_set.media_files[:max_files_per_set]


def process_media_set_for_report(
    media_set: MediaSet,
    *,
    unsorted_root: Path,
    report_text_path: Path,
    default_date: str,
    max_files_per_set: int,
    s3ctx: S3Context | None,
    block_polygons: dict[str, list[list[tuple[float, float]]]],
    use_exiftool: bool,
    exiftool_cmd: str,
    sample_every: int,
    max_points: int,
    block_bounds: dict[str, list[tuple[float, float, float, float]]] | None,
    folder_density: int,
    force_sidecar_and_metadata: bool,
    inventory: dict[str, dict[str, Any]],
    media_metadata: dict[str, dict[str, Any]],
    block_order: dict[str, int] | None,
    progress: SorterProgressTracker,
) -> dict[str, Any]:
    """Process one media set and append its report record.

    Args:
        media_set: Media set to process.
        unsorted_root: Root directory for unsorted media.
        report_text_path: Path to the plaintext report file.
        default_date: Date string used when no other candidate is available.
        max_files_per_set: Maximum files to analyze from the set.
        s3ctx: Optional S3 context for remote runs.
        block_polygons: Parsed block polygons keyed by block name.
        use_exiftool: Whether to sample additional points with exiftool.
        exiftool_cmd: Exiftool command to invoke when sampling metadata.
        sample_every: Exiftool sampling interval.
        max_points: Maximum number of metadata points to collect.
        block_bounds: Optional bounding boxes for coarse block filtering.
        folder_density: Number of metadata samples to take when no sidecar is used.
        force_sidecar_and_metadata: Whether to sample metadata even when a sidecar exists.
        inventory: Inventory data keyed by relative path.
        media_metadata: Cached media metadata for S3 runs.
        block_order: Optional block ordering map.
        progress: Progress tracker for the current run.

    Returns:
        The structured set report record.
    """
    progress.current_set = media_set.set_path.relative_to(unsorted_root).as_posix()
    progress.current_file = None
    progress.write(
        status="running",
        phase="processing_set",
        message=f"starting set {progress.processed_sets + 1} of {progress.total_sets}",
    )

    assignments = GPS_ASSIGNMENT.assign_media_set(
        media_set,
        media_files=media_files_for_analysis(
            media_set,
            max_files_per_set=max_files_per_set,
        ),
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

    set_record = SET_REPORTS.build_set_report_record(
        unsorted_root,
        media_set,
        assignments,
        build_set_date_info(
            media_set,
            default_date,
            unsorted_root,
            inventory,
            media_metadata,
            s3ctx,
            use_exiftool=use_exiftool,
            exiftool_cmd=exiftool_cmd,
            s3_key_from_rel=GPS_LOCALIZATION.s3_key_from_rel,
            ensure_s3_media_local=GPS_LOCALIZATION.ensure_s3_media_local,
        ),
        block_order=block_order,
        waypoint_1_point=(
            GPS_LOCALIZATION.first_file_gps_point(
                media_set.media_files[0],
                s3ctx=s3ctx,
            )
            if media_set.source.lower() == "m3m"
            and media_set.mode == "folder-set"
            and media_set.media_files
            else None
        ),
    )
    REPORTING_IO.append_report_set(report_text_path, set_record)
    progress.processed_sets += 1
    progress.current_file = None
    progress.write(
        status="running",
        phase="processing_sets",
        message="set complete",
    )
    return set_record


def process_discovered_sets(
    discovered_sets: list[MediaSet],
    *,
    unsorted_root: Path,
    report_text_path: Path,
    default_date: str,
    max_files_per_set: int,
    s3ctx: S3Context | None,
    block_polygons: dict[str, list[list[tuple[float, float]]]],
    use_exiftool: bool,
    exiftool_cmd: str,
    sample_every: int,
    max_points: int,
    block_bounds: dict[str, list[tuple[float, float, float, float]]] | None,
    folder_density: int,
    force_sidecar_and_metadata: bool,
    inventory: dict[str, dict[str, Any]],
    media_metadata: dict[str, dict[str, Any]],
    block_order: dict[str, int] | None,
    progress: SorterProgressTracker,
    previous_report: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Process every discovered set and collect structured report records.

    Args:
        discovered_sets: Media sets discovered for the current run.
        unsorted_root: Root directory for unsorted media.
        report_text_path: Path to the plaintext report file.
        default_date: Date string used when no other candidate is available.
        max_files_per_set: Maximum files to analyze from each set.
        s3ctx: Optional S3 context for remote runs.
        block_polygons: Parsed block polygons keyed by block name.
        use_exiftool: Whether to sample additional points with exiftool.
        exiftool_cmd: Exiftool command to invoke when sampling metadata.
        sample_every: Exiftool sampling interval.
        max_points: Maximum number of metadata points to collect.
        block_bounds: Optional bounding boxes for coarse block filtering.
        folder_density: Number of metadata samples to take when no sidecar is used.
        force_sidecar_and_metadata: Whether to sample metadata even when a sidecar exists.
        inventory: Inventory data keyed by relative path.
        media_metadata: Cached media metadata for S3 runs.
        block_order: Optional block ordering map.
        progress: Progress tracker for the current run.
        previous_report: Optional previous JSON report used for unchanged-set reuse.

    Returns:
        A list of structured set report records.
    """
    set_reports: list[dict[str, Any]] = []
    current_inventory = SET_REUSE.build_inventory_path_index(inventory)
    previous_reuse = SET_REUSE.build_set_reuse_index(previous_report)
    progress.write(
        status="running",
        phase="processing_sets",
        message=f"discovered {progress.total_sets} sets",
    )

    for media_set in discovered_sets:
        reused_record = SET_REUSE.reusable_set_record(
            media_set,
            unsorted_root=unsorted_root,
            current_inventory=current_inventory,
            previous=previous_reuse,
        )
        if reused_record is not None:
            REPORTING_IO.append_report_set(report_text_path, reused_record)
            set_reports.append(reused_record)
            progress.processed_sets += 1
            progress.current_set = SET_REUSE.media_set_relative_path(
                media_set,
                unsorted_root,
            )
            progress.current_file = None
            progress.write(
                status="running",
                phase="processing_sets",
                message="reused unchanged set from previous report",
            )
            continue

        try:
            set_reports.append(
                process_media_set_for_report(
                    media_set,
                    unsorted_root=unsorted_root,
                    report_text_path=report_text_path,
                    default_date=default_date,
                    max_files_per_set=max_files_per_set,
                    s3ctx=s3ctx,
                    block_polygons=block_polygons,
                    use_exiftool=use_exiftool,
                    exiftool_cmd=exiftool_cmd,
                    sample_every=sample_every,
                    max_points=max_points,
                    block_bounds=block_bounds,
                    folder_density=folder_density,
                    force_sidecar_and_metadata=force_sidecar_and_metadata,
                    inventory=inventory,
                    media_metadata=media_metadata,
                    block_order=block_order,
                    progress=progress,
                )
            )
        except Exception as exc:
            failure_record = SET_REPORTS.build_failed_set_report_record(
                media_set,
                unsorted_root=unsorted_root,
                error=exc,
            )
            REPORTING_IO.append_report_set(report_text_path, failure_record)
            set_reports.append(failure_record)
            progress.processed_sets += 1
            progress.current_file = None
            progress.write(
                status="running",
                phase="processing_sets",
                message=f"set failed; continuing: {exc}",
            )

    return set_reports


def discover_sorter_media_sets(
    unsorted_root: Path,
    *,
    max_sets: int,
    source_args: list[str],
    s3ctx: S3Context | None,
) -> list[MediaSet]:
    """Discover the media sets the sorter should process.

    Args:
        unsorted_root: Root directory for unsorted media.
        max_sets: Maximum number of sets to return.
        source_args: Source filters supplied on the command line.
        s3ctx: Optional S3 context for remote discovery.

    Returns:
        The discovered media sets.
    """
    return discover_media_sets_for_source(
        unsorted_root,
        s3ctx=s3ctx,
        max_sets=max_sets,
        include_sources=RUNTIME.resolve_sorter_sources(source_args),
    )


__all__ = [
    "SorterProgressTracker",
    "count_reused_set_reports",
    "discover_media_sets_for_source",
    "discover_sorter_media_sets",
    "load_block_context",
    "load_media_metadata_cache",
    "media_files_for_analysis",
    "prepare_sorter_inventory",
    "process_discovered_sets",
    "process_media_set_for_report",
    "write_final_sorter_outputs",
]
