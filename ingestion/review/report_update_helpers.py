"""Shared helpers for updating map-ingestion report payloads.

Post-processing stages keep their own domain logic, but they all need the same payload update
shape: clone the incoming report, preserve existing top-level sections, merge summary fields,
and replace generated sections such as ``sets`` or ``review_queue``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import copy
from typing import Any

from ingestion.review.review_queue import build_unsorted_review_queue, review_queue_summary
from ingestion.contracts.sorting_candidates import sorting_candidate_status
from common.values.summary_values import sorted_string_counts


def updated_report_payload(
    report: Mapping[str, Any],
    *,
    sets: Sequence[Mapping[str, Any]] | None = None,
    summary_updates: Mapping[str, Any] | None = None,
    review_queue: Sequence[Mapping[str, Any]] | None = None,
    extra_sections: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Return a cloned report with selected top-level sections replaced.

    Args:
        report: Existing intake or post-processing report payload.
        sets: Optional replacement set records.
        summary_updates: Summary keys to merge into the existing report summary.
        review_queue: Optional replacement review queue rows.
        extra_sections: Additional top-level sections to replace, such as derivative jobs.

    Returns:
        Deep-copied report payload with requested section updates applied.
        Replacement values retain their references; sequence containers are copied.
    """

    updated = copy.deepcopy(dict(report))
    if summary_updates:
        summary = dict(updated.get("summary") or {})
        summary.update(summary_updates)
        updated["summary"] = summary
    if review_queue is not None:
        updated["review_queue"] = list(review_queue)
    if sets is not None:
        updated["sets"] = list(sets)
    if extra_sections:
        updated.update(extra_sections)
    return updated


def updated_review_queue_report_payload(
    report: Mapping[str, Any],
    *,
    sets: Sequence[Mapping[str, Any]],
    summary_updates: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Return a cloned report with refreshed sets, review queue, and status summaries.

    Args:
        report: Existing intake or post-processing report payload.
        sets: Replacement set records after a post-processing stage has updated candidates.
        summary_updates: Additional stage-specific summary keys to merge into the report.

    Returns:
        Deep-copied report payload with ``sets``, ``review_queue``, ``by_sorting_status``,
        and ``summary.review_queue`` refreshed from the replacement set records.
    """

    review_queue = build_unsorted_review_queue(sets)
    return updated_report_payload(
        report,
        sets=sets,
        review_queue=review_queue,
        summary_updates={
            "by_sorting_status": sorted_string_counts(
                sorting_candidate_status(item) for item in sets
            ),
            "review_queue": review_queue_summary(review_queue),
            **(summary_updates or {}),
        },
    )


__all__ = ["updated_report_payload", "updated_review_queue_report_payload"]
