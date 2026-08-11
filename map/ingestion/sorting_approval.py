"""Build inert approval and rollback manifests for unsorted-media sorting candidates.

The approval manifest is the explicit operator handoff between map-ingestion reports and the
guarded S3 copy/tagging step. Ready candidates remain pending until their set IDs are approved,
and execution moves accepted source media by deleting each source object only after its sorted
destination copy is verified. Direct candidate and rollback owners build the inert operation
payloads; this module composes complete manifests and owns their filesystem workflow.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterable, Mapping

from map.ingestion.report_sets import report_source, report_source_bucket
from map.ingestion.sorting_approval_candidates import (
    build_approval_candidates,
    build_skipped_sets,
)
from map.ingestion.sorting_rollback_operations import (
    approved_candidates,
    build_rollback_operations,
)
from scripts.json_helpers import write_json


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

    timestamp = generated_at or datetime.now(UTC).replace(microsecond=0).isoformat()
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
    approved_candidate_entries = [
        item for item in candidates if item["approval"]["status"] == "approved"
    ]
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

    timestamp = generated_at or datetime.now(UTC).replace(microsecond=0).isoformat()
    approved = approved_candidates(approval_plan)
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


def write_sorting_approval_workflow(
    report_path: str | Path,
    approval_output_path: str | Path,
    rollback_output_path: str | Path,
    *,
    approved_set_ids: Iterable[str] = (),
    approved_by: str | None = None,
) -> dict[str, Any]:
    """Read an intake report and write approval plus rollback JSON manifests.

    Args:
        report_path: JSON report path containing unsorted or organized intake sets.
        approval_output_path: Destination path for the approval manifest.
        rollback_output_path: Destination path for the rollback manifest.
        approved_set_ids: Set IDs that should be marked approved in the approval manifest.
        approved_by: Operator identity recorded on approved candidates.

    Returns:
        Paths and summary dictionaries for the written approval and rollback manifests.

    Raises:
        json.JSONDecodeError: If ``report_path`` does not contain valid JSON.
        OSError: If report reading or manifest writing fails.
    """

    _, approval = _approval_plan_from_report_path(
        report_path,
        approved_set_ids=approved_set_ids,
        approved_by=approved_by,
    )
    rollback = build_sorting_rollback_plan(approval)
    approval_file = Path(approval_output_path)
    rollback_file = Path(rollback_output_path)
    write_json(approval_file, approval, create_parents=True, sort_keys=True)
    write_json(rollback_file, rollback, create_parents=True, sort_keys=True)
    return {
        "approval_output": str(approval_file),
        "rollback_output": str(rollback_file),
        "summary": approval["summary"],
        "rollback_summary": rollback["summary"],
    }


def write_sorting_approval_manifest(
    report_path: str | Path,
    approval_output_path: str | Path,
    *,
    approved_set_ids: Iterable[str] = (),
    approved_by: str | None = None,
) -> dict[str, Any]:
    """Read an intake report and write only the approval JSON manifest.

    Review-action workflows use this helper before building execution reports
    because that path writes the rollback manifest together with rollback
    execution output.

    Args:
        report_path: JSON report path containing unsorted or organized intake sets.
        approval_output_path: Destination path for the approval manifest.
        approved_set_ids: Set IDs that should be marked approved in the approval manifest.
        approved_by: Operator identity recorded on approved candidates.

    Returns:
        Path and summary dictionary for the written approval manifest.

    Raises:
        json.JSONDecodeError: If ``report_path`` does not contain valid JSON.
        OSError: If report reading or manifest writing fails.
    """

    _, approval = _approval_plan_from_report_path(
        report_path,
        approved_set_ids=approved_set_ids,
        approved_by=approved_by,
    )
    approval_file = Path(approval_output_path)
    write_json(approval_file, approval, create_parents=True, sort_keys=True)
    return {
        "approval_output": str(approval_file),
        "summary": approval["summary"],
    }


def _approval_plan_from_report_path(
    report_path: str | Path,
    *,
    approved_set_ids: Iterable[str],
    approved_by: str | None,
) -> tuple[Path, dict[str, Any]]:
    """Return a sorting approval plan loaded from a report path."""

    report_file = Path(report_path)
    report = json.loads(report_file.read_text(encoding="utf-8"))
    return report_file, build_sorting_approval_plan(
        report,
        report_uri=str(report_file),
        approved_set_ids=approved_set_ids,
        approved_by=approved_by,
    )
