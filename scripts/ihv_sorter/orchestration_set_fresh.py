"""Fresh set processing helpers for sorter orchestration.

Only fresh-set selection and processing functions are public; completed-set result handling
remains a private dependency on the result-owner module.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

import scripts.ihv_sorter.orchestration_set_results as _orchestration_set_results
from scripts.ihv_sorter.gps_assignment_sets import assign_media_set
from scripts.ihv_sorter.gps_localization import first_file_gps_point
from scripts.ihv_sorter.models import MediaSet
from scripts.ihv_sorter.s3_media_localization import ensure_s3_media_local, s3_key_from_rel
from scripts.ihv_sorter.set_date_resolution import build_set_date_info
from scripts.ihv_sorter.set_reports import build_set_report_record

if TYPE_CHECKING:
    from scripts.ihv_sorter.orchestration_set_processing import SorterSetProcessingRequest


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
    """Process one fresh media set and append its report record.

    Args:
        media_set: Media set to process.
        request: Shared settings for processing discovered sorter sets.

    Returns:
        The structured set report record.
    """

    progress = request.progress
    progress.current_set = media_set.set_path.relative_to(request.unsorted_root).as_posix()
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
    return _orchestration_set_results.append_completed_set_report(
        set_record,
        report_text_path=request.report_text_path,
        progress=progress,
    )


__all__ = [
    "media_files_for_analysis",
    "process_media_set_for_report",
]
