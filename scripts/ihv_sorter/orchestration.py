"""Orchestration helpers for the unsorted-media sorter entrypoint.

The helpers in this module connect discovery, GPS assignment, date resolution, and report
writing into the end-to-end sorter workflow.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ihv_sorter.gps_assignment_sets import GpsAssignmentSettings, assign_media_set
from ihv_sorter.gps_localization import (
    ensure_s3_media_local,
    first_file_gps_point,
    s3_key_from_rel,
)
from ihv_sorter.models import MediaSet, S3Context
from ihv_sorter.orchestration_support import (
    SorterProgressTracker,
    load_block_context,
    prepare_sorter_inventory,
    write_final_sorter_outputs,
)
from ihv_sorter.reporting_io import append_report_set
from ihv_sorter.runtime import resolve_sorter_sources
from ihv_sorter.scan_discovery import discover_sets, discover_sets_from_s3
from ihv_sorter.set_date_resolution import build_set_date_info
from ihv_sorter.set_reports import build_failed_set_report_record, build_set_report_record
from ihv_sorter.set_reuse import (
    build_set_reuse_index,
    reusable_set_record,
)
from ihv_sorter.set_reuse_inventory import (
    build_inventory_path_index,
    media_set_relative_path,
)


@dataclass(frozen=True)
class SorterSetProcessingRequest:
    """Settings shared while processing discovered sorter sets.

    Attributes:
        unsorted_root: Root directory used for relative set labels.
        report_text_path: Plaintext report path receiving rendered set records.
        default_date: Fallback date used when media metadata cannot resolve one.
        max_files_per_set: Maximum media files to analyze per set, or ``0`` for all.
        gps_settings: Shared GPS assignment configuration for per-file and set-level work.
        inventory: Current inventory payload keyed by relative path.
        media_metadata: Mutable metadata cache used during date resolution.
        block_order: Optional block ordering used for set-report seam summaries.
        progress: Progress tracker for heartbeat and status updates.
    """

    unsorted_root: Path
    report_text_path: Path
    default_date: str
    max_files_per_set: int
    gps_settings: GpsAssignmentSettings
    inventory: dict[str, dict[str, Any]]
    media_metadata: dict[str, dict[str, Any]]
    block_order: dict[str, int] | None
    progress: SorterProgressTracker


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
        return discover_sets_from_s3(
            s3ctx,
            max_sets=max(0, max_sets),
            include_sources=include_sources,
        )
    return discover_sets(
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
    request: SorterSetProcessingRequest,
) -> dict[str, Any]:
    """Process one media set and append its report record.

    Args:
        media_set: Media set to process.
        request: Shared settings for processing discovered sorter sets.

    Returns:
        The structured set report record.
    """
    progress = request.progress
    progress.current_set = media_set.set_path.relative_to(
        request.unsorted_root
    ).as_posix()
    progress.current_file = None
    progress.write(
        status="running",
        phase="processing_set",
        message=f"starting set {progress.processed_sets + 1} of {progress.total_sets}",
    )

    assignments = assign_media_set(
        media_set,
        media_files=media_files_for_analysis(
            media_set,
            max_files_per_set=request.max_files_per_set,
        ),
        settings=request.gps_settings,
        progress=progress,
    )

    set_record = build_set_report_record(
        request.unsorted_root,
        media_set,
        assignments,
        build_set_date_info(
            media_set,
            request.default_date,
            request.unsorted_root,
            request.inventory,
            request.media_metadata,
            request.gps_settings.s3ctx,
            use_exiftool=request.gps_settings.use_exiftool,
            exiftool_cmd=request.gps_settings.exiftool_cmd,
            s3_key_from_rel=s3_key_from_rel,
            ensure_s3_media_local=ensure_s3_media_local,
        ),
        block_order=request.block_order,
        waypoint_1_point=(
            first_file_gps_point(
                media_set.media_files[0],
                s3ctx=request.gps_settings.s3ctx,
            )
            if media_set.source.lower() == "m3m"
            and media_set.mode == "folder-set"
            and media_set.media_files
            else None
        ),
    )
    append_report_set(request.report_text_path, set_record)
    mark_set_processed(progress, message="set complete")
    return set_record


def mark_set_processed(
    progress: SorterProgressTracker,
    *,
    message: str,
    current_set: str | None = None,
) -> None:
    """Record one completed set and emit the standard processing progress update.

    Args:
        progress: Progress tracker to update.
        message: Human-readable status detail for the progress event.
        current_set: Optional current set label to store before writing the heartbeat.
    """
    progress.processed_sets += 1
    if current_set is not None:
        progress.current_set = current_set
    progress.current_file = None
    progress.write(
        status="running",
        phase="processing_sets",
        message=message,
    )


def append_reused_set_report(
    media_set: MediaSet,
    reused_record: dict[str, Any],
    request: SorterSetProcessingRequest,
) -> dict[str, Any]:
    """Append a reused set record and update run progress.

    Args:
        media_set: Media set whose previous report record is still valid.
        reused_record: Previous successful set record selected for reuse.
        request: Shared settings for processing discovered sorter sets.

    Returns:
        The reused set report record.
    """
    append_report_set(request.report_text_path, reused_record)
    mark_set_processed(
        request.progress,
        message="reused unchanged set from previous report",
        current_set=media_set_relative_path(
            media_set,
            request.unsorted_root,
        ),
    )
    return reused_record


def append_failed_set_report(
    media_set: MediaSet,
    error: Exception,
    request: SorterSetProcessingRequest,
) -> dict[str, Any]:
    """Append a failed set record and update run progress.

    Args:
        media_set: Media set that failed during fresh processing.
        error: Exception raised while processing the set.
        request: Shared settings for processing discovered sorter sets.

    Returns:
        The failed set report record.
    """
    failure_record = build_failed_set_report_record(
        media_set,
        unsorted_root=request.unsorted_root,
        error=error,
    )
    append_report_set(request.report_text_path, failure_record)
    mark_set_processed(
        request.progress,
        message=f"set failed; continuing: {error}",
    )
    return failure_record


def process_discovered_sets(
    discovered_sets: list[MediaSet],
    *,
    request: SorterSetProcessingRequest,
    previous_report: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Process every discovered set and collect structured report records.

    Args:
        discovered_sets: Media sets discovered for the current run.
        request: Shared settings for processing discovered sorter sets.
        previous_report: Optional previous JSON report used for unchanged-set reuse.

    Returns:
        A list of structured set report records.
    """
    set_reports: list[dict[str, Any]] = []
    current_inventory = build_inventory_path_index(request.inventory)
    previous_reuse = build_set_reuse_index(previous_report)
    progress = request.progress
    progress.write(
        status="running",
        phase="processing_sets",
        message=f"discovered {progress.total_sets} sets",
    )

    for media_set in discovered_sets:
        reused_record = reusable_set_record(
            media_set,
            unsorted_root=request.unsorted_root,
            current_inventory=current_inventory,
            previous=previous_reuse,
        )
        if reused_record is not None:
            set_reports.append(
                append_reused_set_report(
                    media_set,
                    reused_record,
                    request,
                )
            )
            continue

        try:
            set_reports.append(
                process_media_set_for_report(
                    media_set,
                    request,
                )
            )
        except Exception as exc:
            set_reports.append(
                append_failed_set_report(
                    media_set,
                    exc,
                    request,
                )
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
        include_sources=resolve_sorter_sources(source_args),
    )


__all__ = [
    "SorterSetProcessingRequest",
    "SorterProgressTracker",
    "discover_media_sets_for_source",
    "discover_sorter_media_sets",
    "load_block_context",
    "media_files_for_analysis",
    "prepare_sorter_inventory",
    "process_discovered_sets",
    "process_media_set_for_report",
    "write_final_sorter_outputs",
]
