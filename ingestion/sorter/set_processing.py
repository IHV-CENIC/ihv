"""Process fresh, reused, and failed sorter sets through one execution owner.

The CLI supplies one typed request. This module owns set iteration, fresh assignment and
report construction, and outcome selection. The bound output owner appends records and
updates progress. Storage discovery and
final run output remain separate owners.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ingestion.sorter.gps.assignment_sets import GpsAssignmentSettings
from ingestion.sorter.models import MediaSet
from ingestion.sorter.reports.run_outputs import SorterRunOutputs
from ingestion.sorter.set_reuse import reusable_set_record
from ingestion.sorter.set_reuse import build_set_reuse_index
from ingestion.sorter.set_reuse import build_inventory_path_index

from ingestion.sorter.gps.assignment_sets import assign_media_set as _assign_media_set
from ingestion.sorter.gps.localization import first_file_gps_point as _first_file_gps_point
from ingestion.sorter.s3_media_localization import (
    ensure_s3_media_local as _ensure_s3_media_local,
    s3_key_from_rel as _s3_key_from_rel,
)
from ingestion.sorter.set_dates.resolution import build_set_date_info as _build_set_date_info
from ingestion.sorter.reports.set_record import (
    build_set_report_record as _build_set_report_record,
)
from ingestion.sorter.reports.failures import (
    build_failed_set_report_record as _build_failed_set_report_record,
)


@dataclass(frozen=True)
class SorterSetProcessingRequest:
    """Settings shared while processing discovered sorter sets.

    Attributes:
        unsorted_root: Root directory used for relative set labels.
        default_date: Fallback date used when media metadata cannot resolve one.
        max_files_per_set: Maximum media files to analyze per set, or ``0`` for all.
        gps_settings: Shared GPS assignment configuration for per-file and set-level work.
        inventory: Current inventory payload keyed by relative path.
        media_metadata: Mutable metadata cache used during date resolution.
        block_order: Optional block ordering used for set-report seam summaries.
        outputs: Bound report append and progress owner.
    """

    unsorted_root: Path
    default_date: str
    max_files_per_set: int
    gps_settings: GpsAssignmentSettings
    inventory: dict[str, dict[str, Any]]
    media_metadata: dict[str, dict[str, Any]]
    block_order: dict[str, int] | None
    outputs: SorterRunOutputs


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
    progress = request.outputs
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
                request.outputs.append_reused_set_report(
                    reused_record,
                    media_set=media_set,
                    source_root=request.unsorted_root,
                )
            )
            continue

        try:
            set_reports.append(
                _process_media_set_for_report(
                    media_set,
                    request,
                )
            )
        except Exception as exc:
            set_reports.append(
                request.outputs.append_failed_set_report(
                    _build_failed_set_report_record(
                        media_set, unsorted_root=request.unsorted_root, error=exc
                    ),
                    exc,
                )
            )

    return set_reports


def _media_files_for_analysis(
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


def _process_media_set_for_report(
    media_set: MediaSet,
    request: SorterSetProcessingRequest,
) -> dict[str, Any]:
    """Process one fresh media set and append its report record.

    Args:
        media_set: Media set to process.
        request: Shared settings for processing discovered sorter sets.

    Returns:
        The structured set report record.
    """

    progress = request.outputs
    progress.current_set = media_set.set_path.relative_to(request.unsorted_root).as_posix()
    progress.current_file = None
    progress.write(
        status="running",
        phase="processing_set",
        message=f"starting set {progress.processed_sets + 1} of {progress.total_sets}",
    )

    assignments = _assign_media_set(
        media_set,
        media_files=_media_files_for_analysis(
            media_set,
            max_files_per_set=request.max_files_per_set,
        ),
        settings=request.gps_settings,
        progress=progress,
    )

    set_record = _build_set_report_record(
        request.unsorted_root,
        media_set,
        assignments,
        _build_set_date_info(
            media_set,
            request.default_date,
            request.unsorted_root,
            request.inventory,
            request.media_metadata,
            request.gps_settings.s3ctx,
            use_exiftool=request.gps_settings.use_exiftool,
            exiftool_cmd=request.gps_settings.exiftool_cmd,
            s3_key_from_rel=_s3_key_from_rel,
            ensure_s3_media_local=_ensure_s3_media_local,
        ),
        block_order=request.block_order,
        waypoint_1_point=(
            _first_file_gps_point(
                media_set.media_files[0],
                s3ctx=request.gps_settings.s3ctx,
            )
            if media_set.source.lower() == "m3m"
            and media_set.mode == "folder-set"
            and media_set.media_files
            else None
        ),
    )
    return request.outputs.append_set_report(set_record)


__all__ = ["SorterSetProcessingRequest", "process_discovered_sets"]
