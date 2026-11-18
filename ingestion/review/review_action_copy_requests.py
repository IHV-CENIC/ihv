"""Run approved review-action copies through one guarded lifecycle.

Own approved selection, lineage-marker prerequisites and stable report assembly.
The copy execution owner groups sources and verifies copies before deletion.
Storage operations, rollback and artifact persistence keep independent owners."""

from __future__ import annotations
from typing import Any, Mapping
from ingestion.review.review_action_copy_report import (
    copy_move_summary as _copy_move_summary,
    copy_result_row as _copy_result_row,
)
from ingestion.review.review_action_copy_execution import execute_copy_moves
from ingestion.storage.s3_operation_reports import limited_operations as _limited_operations
from ingestion.sorting.sorting_approval_candidates import (
    approved_candidates as _approved_candidates,
)
import os
from ingestion.review.review_action_s3_operations import (
    execute_generated_text_object as _execute_generated_text_object,
)


def run_copy_tagging_request(
    approval_plan: Mapping[str, Any],
    *,
    trigger_copy_tagging: bool,
    execute_copy_tagging: bool,
    max_copy_operations: int = 0,
    endpoint_url: str | None = None,
) -> dict[str, Any]:
    """Build a copy/tagging report from approved sorting candidates.

    Only candidates whose ``approval.status`` is ``approved`` contribute operations. When the
    trigger flag is disabled, the report records the approved operation count but does not emit
    operation rows. When the trigger is enabled and execution is disabled, selected operations
    are returned as dry-run rows. Executed rows copy every selected destination for a source
    key first, then delete that source key once all of its selected destinations are verified.

    Args:
        approval_plan: Approval manifest produced by the sorting approval workflow.
        trigger_copy_tagging: Whether to include selected operation rows in the report.
        execute_copy_tagging: Whether selected rows should call boto3 instead of staying
            in dry-run status.
        max_copy_operations: Maximum selected operations; ``0`` means no explicit limit.
        endpoint_url: Optional S3-compatible endpoint URL passed to boto3.

    Returns:
        Report payload containing trigger flags, operation rows, and summary counts for
        approved, selected, copied, dry-run, failed, and skipped operations.
    """

    approved = _approved_candidates(approval_plan.get("approval_candidates", []))
    operations = [
        (candidate, operation)
        for candidate in approved
        for operation in candidate.get("copy_operations", [])
    ]
    generated_objects = [
        (candidate, item)
        for candidate in approved
        for item in candidate.get("generated_objects", [])
    ]
    selected = _limited_operations(operations, max_copy_operations)
    worker_count = _copy_worker_count(execute_copy_tagging)
    selected_generated = _selected_generated_objects(
        generated_objects,
        operations=operations,
        selected=selected,
    )
    generated_results = _generated_object_results(
        selected_generated if trigger_copy_tagging else [],
        execute=execute_copy_tagging,
        endpoint_url=endpoint_url,
    )
    marker_failure = next(
        (item for item in generated_results if item.get("status") == "failed"),
        None,
    )
    if not trigger_copy_tagging:
        results: list[dict[str, Any]] = []
    elif marker_failure is not None:
        results = [
            _copy_result_row(
                index,
                candidate,
                operation,
                status="failed",
                error=(
                    "lineage marker prerequisite failed: "
                    f"{marker_failure.get('error') or marker_failure.get('destination_key')}"
                ),
            )
            for index, (candidate, operation) in enumerate(selected)
        ]
    elif not execute_copy_tagging:
        results = [
            _copy_result_row(index, candidate, operation, status="dry_run")
            for index, (candidate, operation) in enumerate(selected)
        ]
    else:
        results = execute_copy_moves(
            selected,
            all_operations=operations,
            endpoint_url=endpoint_url,
            worker_count=worker_count,
        )
    summary = _copy_move_summary(
        operations,
        selected,
        results,
        triggered=trigger_copy_tagging,
    )
    summary.update(
        {
            "approved_generated_object_count": len(generated_objects),
            "selected_generated_object_count": (
                len(selected_generated) if trigger_copy_tagging else 0
            ),
            "written_generated_object_count": sum(
                item.get("status") in {"written", "already_present"}
                for item in generated_results
            ),
            "dry_run_generated_object_count": sum(
                item.get("status") == "dry_run" for item in generated_results
            ),
            "failed_generated_object_count": sum(
                item.get("status") == "failed" for item in generated_results
            ),
        }
    )
    return {
        "schema_version": 1,
        "trigger_copy_tagging": trigger_copy_tagging,
        "execute_copy_tagging": execute_copy_tagging,
        "worker_count": max(1, worker_count),
        "summary": summary,
        "operations": results,
        "generated_objects": generated_results,
    }


def _selected_generated_objects(
    generated_objects: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
    *,
    operations: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
    selected: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
) -> list[tuple[Mapping[str, Any], Mapping[str, Any]]]:
    """Select markers only when every media operation for their candidate is selected.

    Args:
        generated_objects: Approved candidate and generated-object pairs.
        operations: Full approved copy-operation list.
        selected: Copy operations selected after limiting.

    Returns:
        Generated-object pairs whose candidate has no unselected media operation.
    """

    all_counts: dict[str, int] = {}
    selected_counts: dict[str, int] = {}
    for candidate, _operation in operations:
        set_id = str(candidate.get("set_id") or "")
        all_counts[set_id] = all_counts.get(set_id, 0) + 1
    for candidate, _operation in selected:
        set_id = str(candidate.get("set_id") or "")
        selected_counts[set_id] = selected_counts.get(set_id, 0) + 1
    return [
        (candidate, item)
        for candidate, item in generated_objects
        if all_counts.get(str(candidate.get("set_id") or ""), 0)
        == selected_counts.get(str(candidate.get("set_id") or ""), -1)
    ]


def _generated_object_results(
    items: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
    *,
    execute: bool,
    endpoint_url: str | None,
) -> list[dict[str, Any]]:
    """Plan or write lineage markers before any source media can move.

    Args:
        items: Approved candidate and generated-object pairs in manifest order.
        execute: Whether to write markers or return dry-run rows.
        endpoint_url: Optional S3-compatible endpoint URL.

    Returns:
        Marker result rows preserving input order. Execution failures become ``failed`` rows
        instead of escaping the report boundary.
    """

    results = []
    for candidate, item in items:
        result = {
            "set_id": candidate.get("set_id"),
            "destination_key": item.get("destination_key"),
            "relation_type": item.get("relation_type"),
            "status": "dry_run",
        }
        if execute:
            try:
                result["status"] = _execute_generated_text_object(
                    str((candidate.get("destination") or {}).get("bucket") or ""),
                    str(item.get("destination_key") or ""),
                    str(item.get("content") or ""),
                    str(item.get("content_type") or "text/plain; charset=utf-8"),
                    endpoint_url,
                )
            except Exception as exc:
                result.update({"status": "failed", "error": str(exc)})
        results.append(result)
    return results


def _copy_worker_count(execute_copy_tagging: bool) -> int:
    """Load the bounded worker count for executable copy/tagging groups.

    Args:
        execute_copy_tagging: Whether this report will perform S3 mutations.

    Returns:
        One for dry runs; otherwise the positive configured worker count, using four when the
        environment value is absent or invalid.
    """

    if not execute_copy_tagging:
        return 1
    default_workers = "4"
    try:
        workers = int(os.environ.get("MAP_REVIEW_ACTION_COPY_WORKERS", default_workers))
    except ValueError:
        return int(default_workers)
    return max(1, workers)


__all__ = ["run_copy_tagging_request"]
