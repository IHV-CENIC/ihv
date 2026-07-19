"""Structured failed-set report records for the unsorted-media sorter."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from scripts.ihv_sorter.models import MediaSet
from scripts.ihv_sorter.set_report_records import build_base_set_report_record


def build_failed_set_report_record(
    media_set: MediaSet,
    *,
    unsorted_root: Path,
    error: Exception,
) -> dict[str, Any]:
    """Build a placeholder report record for a set that failed mid-processing.

    Args:
        media_set: The media set that failed.
        unsorted_root: Root directory used to compute the relative set path.
        error: The exception that caused the failure.

    Returns:
        A structured set report record with status ``failed`` and the error message.
    """

    record = build_base_set_report_record(unsorted_root, media_set)
    record.update({"status": "failed", "error": str(error)})
    return record


__all__ = ["build_failed_set_report_record"]
