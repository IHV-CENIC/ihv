"""Build inert approval and rollback manifests for unsorted-media sorting candidates.

The approval manifest is the explicit operator handoff between map-ingestion reports and the
guarded S3 copy/tagging step. Ready candidates remain pending until their set IDs are approved.
Direct candidate and rollback owners build the inert operation payloads; this module composes
complete manifest payloads without reading or writing report files.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping

from ingestion.contracts.report_sets import report_source, report_source_bucket
from ingestion.sorting.sorting_approval_candidates import (
    approved_candidates as _approved_candidates,
    build_approval_candidates,
    build_skipped_sets,
)
from ingestion.sorting.sorting_rollback_operations import (
    build_rollback_operations,
)
from common.values.time_helpers import utc_now_iso_offset as _utc_now_iso_offset


def build_sorting_approval_plan(
    report: Mapping[str, Any],
    *,
    report_uri: str | None = None,
    approved_set_ids: Iterable[str] = (),
    approved_by: str | None = None,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Build a reviewable approval manifest from an unsorted-intake report.

    The manifest is intentionally inert. It records exact source and destination objects,
    but does not imply approval unless a set ID is explicitly listed in ``approved_set_ids``.

    Args:
        report: Unsorted intake or asset-organization report containing ``sets`` entries.
        report_uri: Optional path or URI recorded as the source report for auditability.
        approved_set_ids: Set IDs that should be marked approved in the manifest.
        approved_by: Operator identity recorded on approved candidates.
        generated_at: Optional ISO timestamp. The current UTC time is used when omitted.

    Returns:
        Approval manifest with safety flags, summary counts, ready-set candidates, skipped
        non-ready sets, and per-file copy operations for each ready candidate.

    Examples:
        >>> plan = build_sorting_approval_plan(
        ...     {"source": {"bucket": "ihv-cenic"}, "sets": []},
        ...     generated_at="2026-06-11T12:00:00+00:00",
        ... )
        >>> plan["summary"]["ready_candidate_count"]
        0
    """

    timestamp = generated_at or _utc_now_iso_offset(timespec="seconds")
    source = report_source(report)
    source_bucket = report_source_bucket(report)
    candidates = build_approval_candidates(
        report,
        source_bucket=source_bucket,
        report_uri=report_uri,
        approved_set_ids=approved_set_ids,
        approved_by=approved_by,
        generated_at=timestamp,
    )
    approved_candidate_entries = _approved_candidates(candidates)
    skipped = build_skipped_sets(report)
    return {
        "schema_version": 1,
        "generated_at": timestamp,
        "source_report": report_uri,
        "source": source,
        "safety": {
            "copy_is_source_retaining": False,
            "copy_step_requires_approved_status": True,
            "delete_source_objects": True,
            "delete_source_after_verified_destination": True,
            "rollback_deletes_destination_copies_only": True,
        },
        "summary": {
            "ready_candidate_count": len(candidates),
            "approved_candidate_count": len(approved_candidate_entries),
            "pending_candidate_count": len(candidates) - len(approved_candidate_entries),
            "skipped_set_count": len(skipped),
            "approved_object_count": sum(
                len(item["copy_operations"]) for item in approved_candidate_entries
            ),
            "approved_generated_object_count": sum(
                len(item.get("generated_objects") or []) for item in approved_candidate_entries
            ),
        },
        "approval_candidates": candidates,
        "skipped_sets": skipped,
    }


def build_sorting_rollback_plan(
    approval_plan: Mapping[str, Any],
    *,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Build a rollback manifest for approved copy/tagging operations.

    Only approved candidates contribute rollback operations. Each rollback operation points at
    the approved destination copy and carries the original source key and ETag so execution can
    verify the source object before deleting the destination copy.

    Args:
        approval_plan: Approval manifest produced by :func:`build_sorting_approval_plan`.
        generated_at: Optional ISO timestamp. The current UTC time is used when omitted.

    Returns:
        Rollback manifest with safety flags, summary counts, and destination-copy delete
        operations for approved candidates.
    """

    timestamp = generated_at or _utc_now_iso_offset(timespec="seconds")
    approved = _approved_candidates(approval_plan.get("approval_candidates", []))
    operations = build_rollback_operations(approved)
    return {
        "schema_version": 1,
        "generated_at": timestamp,
        "source_approval_plan": approval_plan.get("source_report"),
        "safety": {
            "delete_source_objects": False,
            "delete_destination_copies": True,
            "verify_source_objects_before_rollback": True,
        },
        "summary": {
            "approved_candidate_count": len(approved),
            "rollback_operation_count": len(operations),
        },
        "rollback_operations": operations,
    }


__all__ = ["build_sorting_approval_plan", "build_sorting_rollback_plan"]
