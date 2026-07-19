"""Per-set reuse and fresh-processing decision loop for sorter orchestration.

Fresh set assignment/date/report construction lives in
:mod:`scripts.ihv_sorter.orchestration_set_fresh`. Result appends and completed-set progress
updates
live in :mod:`scripts.ihv_sorter.orchestration_set_results`.

Only the request type, request builder, and set-processing entrypoint are public here; sibling
orchestration modules remain private implementation dependencies.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scripts.ihv_sorter.gps_assignment_sets import GpsAssignmentSettings
import scripts.ihv_sorter.orchestration_set_fresh as _orchestration_set_fresh
import scripts.ihv_sorter.orchestration_set_results as _orchestration_set_results
from scripts.ihv_sorter.models import MediaSet, SorterOutputPaths
from scripts.ihv_sorter.orchestration_support import SorterProgressTracker
from scripts.ihv_sorter.set_reuse import reusable_set_record
from scripts.ihv_sorter.set_reuse_index import build_set_reuse_index
from scripts.ihv_sorter.set_reuse_inventory import build_inventory_path_index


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


def build_set_processing_request(
    args: argparse.Namespace,
    *,
    unsorted_root: Path,
    output_paths: SorterOutputPaths,
    gps_settings: GpsAssignmentSettings,
    inventory: dict[str, dict[str, Any]],
    media_metadata: dict[str, dict[str, Any]],
    block_order: dict[str, int] | None,
    progress: SorterProgressTracker,
) -> SorterSetProcessingRequest:
    """Build the per-set processing request from resolved run state.

    Args:
        args: Parsed sorter CLI arguments.
        unsorted_root: Root directory used for relative set labels.
        output_paths: Resolved sorter report paths.
        gps_settings: GPS assignment settings for this run.
        inventory: Current inventory payload keyed by relative path.
        media_metadata: Mutable metadata cache used during date resolution.
        block_order: Optional block ordering used for set-report seam summaries.
        progress: Progress tracker for heartbeat and status updates.

    Returns:
        Request object consumed by :func:`process_discovered_sets`.
    """
    return SorterSetProcessingRequest(
        unsorted_root=unsorted_root,
        report_text_path=output_paths.report_text_path,
        default_date=args.date,
        max_files_per_set=args.max_files_per_set,
        gps_settings=gps_settings,
        inventory=inventory,
        media_metadata=media_metadata,
        block_order=block_order,
        progress=progress,
    )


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
                _orchestration_set_results.append_reused_set_report(
                    media_set,
                    reused_record,
                    unsorted_root=request.unsorted_root,
                    report_text_path=request.report_text_path,
                    progress=request.progress,
                )
            )
            continue

        try:
            set_reports.append(
                _orchestration_set_fresh.process_media_set_for_report(
                    media_set,
                    request,
                )
            )
        except Exception as exc:
            set_reports.append(
                _orchestration_set_results.append_failed_set_report(
                    media_set,
                    exc,
                    unsorted_root=request.unsorted_root,
                    report_text_path=request.report_text_path,
                    progress=request.progress,
                )
            )

    return set_reports


__all__ = [
    "SorterSetProcessingRequest",
    "build_set_processing_request",
    "process_discovered_sets",
]
