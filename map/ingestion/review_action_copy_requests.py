"""Select approved review-action copies and compose copy/tagging reports.

This owner turns approved manifest candidates into bounded report rows and delegates lineage
marker writes plus grouped copy/delete mutations to the direct execution owner.
"""

from __future__ import annotations

from typing import Any, Mapping

from map.ingestion.review_action_copy_execution import (
    copy_worker_count as _copy_worker_count,
    execute_copy_move_groups as _execute_copy_move_groups,
    generated_object_results as _generated_object_results,
)
from map.ingestion.review_action_copy_report import (
    copy_move_summary as _copy_move_summary,
    copy_result_row as _copy_result_row,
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

    operations = [
        (candidate, operation)
        for candidate in approval_plan.get("approval_candidates", [])
        if (candidate.get("approval") or {}).get("status") == "approved"
        for operation in candidate.get("copy_operations", [])
    ]
    generated_objects = [
        (candidate, item)
        for candidate in approval_plan.get("approval_candidates", [])
        if (candidate.get("approval") or {}).get("status") == "approved"
        for item in candidate.get("generated_objects", [])
    ]
    return _copy_move_report(
        operations,
        generated_objects,
        trigger_copy_tagging=trigger_copy_tagging,
        execute_copy_tagging=execute_copy_tagging,
        max_copy_operations=max_copy_operations,
        endpoint_url=endpoint_url,
    )


def _copy_move_report(
    operations: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
    generated_objects: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
    *,
    trigger_copy_tagging: bool,
    execute_copy_tagging: bool,
    max_copy_operations: int,
    endpoint_url: str | None,
) -> dict[str, Any]:
    """Compose the copy/move report envelope for approved source operations.

    Args:
        operations: Approved candidate and copy-operation pairs.
        generated_objects: Approved candidate and lineage-marker pairs.
        trigger_copy_tagging: Whether selected operation rows should be emitted.
        execute_copy_tagging: Whether selected rows should execute S3 mutations.
        max_copy_operations: Maximum selected operations; ``0`` means no explicit limit.
        endpoint_url: Optional S3-compatible endpoint URL.

    Returns:
        Copy/move report payload with trigger flags, worker count, summary counts, and rows.
    """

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
        results = _execute_copy_move_groups(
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


def _limited_operations(
    operations: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
    max_operations: int,
) -> list[tuple[Mapping[str, Any], Mapping[str, Any]]]:
    """Select the stable operation prefix allowed by a report limit.

    Args:
        operations: Full approved copy-operation list.
        max_operations: Positive maximum operation count; nonpositive values mean unlimited.

    Returns:
        Selected operation prefix in manifest order.
    """

    limit = max_operations if max_operations > 0 else len(operations)
    return operations[:limit]


__all__ = ["run_copy_tagging_request"]
