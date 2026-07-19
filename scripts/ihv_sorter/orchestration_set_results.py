"""Set-result append and progress helpers for sorter orchestration.

Only result-appending operations and progress updates are public; report, failure-record, and
reuse-path helpers remain private implementation dependencies.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from scripts.ihv_sorter.models import MediaSet
from scripts.ihv_sorter.orchestration_support import SorterProgressTracker
from scripts.ihv_sorter.reporting_io import append_report_set as _append_report_set
from scripts.ihv_sorter.set_report_failures import (
    build_failed_set_report_record as _build_failed_set_report_record,
)
from scripts.ihv_sorter.set_reuse_inventory import (
    media_set_relative_path as _media_set_relative_path,
)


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


def append_completed_set_report(
    set_record: dict[str, Any],
    *,
    report_text_path: Path,
    progress: SorterProgressTracker,
) -> dict[str, Any]:
    """Append a freshly processed set record and update run progress.

    Args:
        set_record: Successful set report record from fresh processing.
        report_text_path: Plaintext report path receiving rendered set records.
        progress: Progress tracker to update after the append succeeds.

    Returns:
        The appended set report record.
    """

    _append_report_set(report_text_path, set_record)
    mark_set_processed(progress, message="set complete")
    return set_record


def append_reused_set_report(
    media_set: MediaSet,
    reused_record: dict[str, Any],
    *,
    unsorted_root: Path,
    report_text_path: Path,
    progress: SorterProgressTracker,
) -> dict[str, Any]:
    """Append a reused set record and update run progress.

    Args:
        media_set: Media set whose previous report record is still valid.
        reused_record: Previous successful set record selected for reuse.
        unsorted_root: Root directory used to derive the report set label.
        report_text_path: Plaintext report path receiving rendered set records.
        progress: Progress tracker to update after the append succeeds.

    Returns:
        The reused set report record.
    """

    _append_report_set(report_text_path, reused_record)
    mark_set_processed(
        progress,
        message="reused unchanged set from previous report",
        current_set=_media_set_relative_path(
            media_set,
            unsorted_root,
        ),
    )
    return reused_record


def append_failed_set_report(
    media_set: MediaSet,
    error: Exception,
    *,
    unsorted_root: Path,
    report_text_path: Path,
    progress: SorterProgressTracker,
) -> dict[str, Any]:
    """Append a failed set record and update run progress.

    Args:
        media_set: Media set that failed during fresh processing.
        error: Exception raised while processing the set.
        unsorted_root: Root directory used to derive the report set label.
        report_text_path: Plaintext report path receiving rendered set records.
        progress: Progress tracker to update after the append succeeds.

    Returns:
        The failed set report record.
    """

    failure_record = _build_failed_set_report_record(
        media_set,
        unsorted_root=unsorted_root,
        error=error,
    )
    _append_report_set(report_text_path, failure_record)
    mark_set_processed(
        progress,
        message=f"set failed; continuing: {error}",
    )
    return failure_record


__all__ = [
    "append_completed_set_report",
    "append_failed_set_report",
    "append_reused_set_report",
    "mark_set_processed",
]
