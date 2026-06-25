"""Plan and execute guarded S3 actions for reviewed map sorting decisions.

This module turns approved sorting and rollback manifests into report rows for Dagster and CLI
workflows. Copy/tagging and rollback execution are opt-in: trigger flags decide whether report
rows are generated, while execute flags decide whether the helper calls the AWS CLI. Per-object
execution failures are captured in the returned report instead of aborting the whole request.
"""

from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import os
from typing import Any, Mapping

from map.ingestion.review_action_s3_execution import (
    CommandRunner,
    execute_copy_operation,
    execute_rollback_operation,
    execute_source_delete_operation,
)
from map.ingestion.s3_operation_reports import (
    S3OperationReportSpec,
    s3_operation_report,
)

_MOVE_SUCCESS_STATUSES = {"copied", "moved"}


def run_copy_tagging_request(
    approval_plan: Mapping[str, Any],
    *,
    trigger_copy_tagging: bool,
    execute_copy_tagging: bool,
    max_copy_operations: int = 0,
    endpoint_url: str | None = None,
    aws_cli: str | None = None,
    runner: CommandRunner | None = None,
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
        execute_copy_tagging: Whether selected rows should call the AWS CLI instead of staying
            in dry-run status.
        max_copy_operations: Maximum selected operations; ``0`` means no explicit limit.
        endpoint_url: Optional S3-compatible endpoint URL passed to ``aws s3api``.
        aws_cli: Optional AWS CLI executable path. ``MAP_AWS_CLI`` or ``aws`` is used when
            omitted.
        runner: Optional command runner used by tests or callers that need command injection.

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
    return _copy_move_report(
        operations,
        trigger_copy_tagging=trigger_copy_tagging,
        execute_copy_tagging=execute_copy_tagging,
        max_copy_operations=max_copy_operations,
        endpoint_url=endpoint_url,
        aws_cli=aws_cli,
        runner=runner,
    )


def run_rollback_request(
    rollback_plan: Mapping[str, Any],
    *,
    trigger_rollback: bool,
    execute_rollback: bool,
    max_rollback_operations: int = 0,
    endpoint_url: str | None = None,
    aws_cli: str | None = None,
    runner: CommandRunner | None = None,
) -> dict[str, Any]:
    """Build a rollback report from approved destination-copy operations.

    Rollback only deletes destination copies from a rollback manifest and never deletes source
    objects. As with copy/tagging, trigger and execute flags are separate so operators can
    review a dry-run report before enabling destructive destination-copy deletion.

    Args:
        rollback_plan: Rollback manifest produced from an approval plan.
        trigger_rollback: Whether to include selected rollback rows in the report.
        execute_rollback: Whether selected rows should call the AWS CLI instead of staying in
            dry-run status.
        max_rollback_operations: Maximum selected operations; ``0`` means no explicit limit.
        endpoint_url: Optional S3-compatible endpoint URL passed to ``aws s3api``.
        aws_cli: Optional AWS CLI executable path. ``MAP_AWS_CLI`` or ``aws`` is used when
            omitted.
        runner: Optional command runner used by tests or callers that need command injection.

    Returns:
        Report payload containing trigger flags, operation rows, and summary counts for
        available, selected, deleted, dry-run, failed, and skipped rollback operations.
    """

    operations = list(rollback_plan.get("rollback_operations", []))
    return s3_operation_report(
        operations,
        spec=S3OperationReportSpec(
            total_count_key="rollback_operation_count",
            trigger_key="trigger_rollback",
            trigger=trigger_rollback,
            execute_key="execute_rollback",
            execute=execute_rollback,
            max_operations=max_rollback_operations,
            success_status="deleted",
        ),
        build_result=lambda operation: _rollback_result(
            operation,
            execute=execute_rollback,
            endpoint_url=endpoint_url,
            aws_cli=aws_cli,
            runner=runner,
        ),
    )


def _copy_worker_count(execute_copy_tagging: bool) -> int:
    """Return the bounded worker count for executable copy/tagging rows."""

    if not execute_copy_tagging:
        return 1
    default_workers = "16" if os.environ.get("MAP_REVIEW_ACTION_S3_RUNTIME") == "cli" else "32"
    try:
        workers = int(os.environ.get("MAP_REVIEW_ACTION_COPY_WORKERS", default_workers))
    except ValueError:
        return int(default_workers)
    return max(1, workers)


def _copy_move_report(
    operations: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
    *,
    trigger_copy_tagging: bool,
    execute_copy_tagging: bool,
    max_copy_operations: int,
    endpoint_url: str | None,
    aws_cli: str | None,
    runner: CommandRunner | None,
) -> dict[str, Any]:
    """Return the copy/move report envelope for approved source operations."""

    selected = _limited_operations(operations, max_copy_operations)
    worker_count = _copy_worker_count(execute_copy_tagging)
    if not trigger_copy_tagging:
        results: list[dict[str, Any]] = []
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
            aws_cli=aws_cli,
            runner=runner,
            worker_count=worker_count,
        )
    return {
        "schema_version": 1,
        "trigger_copy_tagging": trigger_copy_tagging,
        "execute_copy_tagging": execute_copy_tagging,
        "worker_count": max(1, worker_count),
        "summary": _copy_move_summary(
            operations,
            selected,
            results,
            triggered=trigger_copy_tagging,
        ),
        "operations": results,
    }


def _limited_operations(
    operations: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
    max_operations: int,
) -> list[tuple[Mapping[str, Any], Mapping[str, Any]]]:
    """Return copy operations selected by the max-operation limit."""

    limit = max_operations if max_operations > 0 else len(operations)
    return operations[:limit]


def _execute_copy_move_groups(
    selected: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
    *,
    all_operations: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
    endpoint_url: str | None,
    aws_cli: str | None,
    runner: CommandRunner | None,
    worker_count: int,
) -> list[dict[str, Any]]:
    """Execute selected copy operations grouped by source key before source deletion."""

    groups = _copy_move_groups(selected, all_operations)

    def build_group_results(group: dict[str, Any]) -> list[dict[str, Any]]:
        return _execute_copy_move_group(
            group,
            endpoint_url=endpoint_url,
            aws_cli=aws_cli,
            runner=runner,
        )

    if max(1, worker_count) == 1 or len(groups) <= 1:
        grouped_results = [build_group_results(group) for group in groups]
    else:
        with ThreadPoolExecutor(max_workers=max(1, worker_count)) as executor:
            grouped_results = list(executor.map(build_group_results, groups))
    rows = [row for group_rows in grouped_results for row in group_rows]
    rows.sort(key=lambda item: int(item.pop("_operation_index")))
    return rows


def _copy_move_groups(
    selected: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
    all_operations: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
) -> list[dict[str, Any]]:
    """Group selected copy operations by source key in first-seen order."""

    total_counts = Counter(_source_key(operation) for _, operation in all_operations)
    selected_counts = Counter(_source_key(operation) for _, operation in selected)
    duplicate_destination_keys = _same_size_duplicate_destination_keys(all_operations)
    grouped: dict[str, dict[str, Any]] = {}
    for index, (candidate, operation) in enumerate(selected):
        source_key = _source_key(operation)
        operation = _operation_with_duplicate_destination_allowance(
            operation,
            duplicate_destination_keys,
        )
        if source_key not in grouped:
            grouped[source_key] = {
                "source_key": source_key,
                "delete_source": selected_counts[source_key] == total_counts[source_key],
                "items": [],
            }
        grouped[source_key]["items"].append((index, candidate, operation))
    return list(grouped.values())


def _execute_copy_move_group(
    group: Mapping[str, Any],
    *,
    endpoint_url: str | None,
    aws_cli: str | None,
    runner: CommandRunner | None,
) -> list[dict[str, Any]]:
    """Copy all destinations for one source key, then delete the source once."""

    copied_rows: list[dict[str, Any]] = []
    failed_rows: list[dict[str, Any]] = []
    items = list(group.get("items") or [])
    for index, candidate, operation in items:
        try:
            execution = execute_copy_operation(
                operation,
                candidate,
                endpoint_url,
                aws_cli,
                runner,
            )
        except Exception as exc:
            failed_rows.append(
                _copy_result_row(
                    index,
                    candidate,
                    operation,
                    status="failed",
                    error=str(exc),
                )
            )
            continue
        copied_rows.append(
            _copy_result_row(
                index,
                candidate,
                operation,
                status="copied",
                destination_state=str(execution.get("destination_state") or "copied"),
            )
        )
    if failed_rows:
        return [
            {
                **row,
                "source_delete_status": "kept_after_copy_failure",
            }
            for row in copied_rows
        ] + failed_rows
    if not bool(group.get("delete_source")):
        return [
            {
                **row,
                "source_delete_status": "not_selected_for_delete",
            }
            for row in copied_rows
        ]
    try:
        _, delete_candidate, delete_operation = items[0]
        delete_status = execute_source_delete_operation(
            delete_operation,
            delete_candidate,
            endpoint_url,
            aws_cli,
            runner,
        )
    except Exception as exc:  # pragma: no cover - exercised through tests with runner stubs.
        return [
            {
                **row,
                "status": "failed",
                "source_delete_status": "failed",
                "error": f"source delete failed after verified copy: {exc}",
            }
            for row in copied_rows
        ]
    return [
        {
            **row,
            "status": "moved",
            "source_delete_status": delete_status,
        }
        for row in copied_rows
    ]


def _copy_result_row(
    operation_index: int,
    candidate: Mapping[str, Any],
    operation: Mapping[str, Any],
    *,
    status: str,
    destination_state: str | None = None,
    error: str | None = None,
) -> dict[str, Any]:
    """Return one copy/move operation result row."""

    result = {
        "_operation_index": operation_index,
        "set_id": candidate.get("set_id"),
        "source_key": operation.get("source_key"),
        "source_etag": operation.get("source_etag"),
        "destination_key": operation.get("destination_key"),
        "status": status,
    }
    if destination_state:
        result["destination_state"] = destination_state
    if error:
        result["error"] = error
    return result


def _copy_move_summary(
    operations: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
    selected: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
    results: list[Mapping[str, Any]],
    *,
    triggered: bool,
) -> dict[str, int]:
    """Build copy/move status counts for guarded review-action execution."""

    return {
        "approved_operation_count": len(operations),
        "selected_operation_count": len(selected) if triggered else 0,
        "executed_operation_count": sum(
            1 for item in results if item["status"] in _MOVE_SUCCESS_STATUSES
        ),
        "moved_operation_count": sum(1 for item in results if item["status"] == "moved"),
        "copied_operation_count": sum(1 for item in results if item["status"] == "copied"),
        "dry_run_operation_count": sum(
            1 for item in results if item["status"] == "dry_run"
        ),
        "failed_operation_count": sum(1 for item in results if item["status"] == "failed"),
        "skipped_operation_count": len(operations) - len(selected),
        "source_deleted_operation_count": sum(
            1 for item in results if item.get("source_delete_status") == "deleted"
        ),
        "source_already_absent_operation_count": sum(
            1 for item in results if item.get("source_delete_status") == "already_absent"
        ),
    }


def _source_key(operation: Mapping[str, Any]) -> str:
    """Return the source key for grouping copy operations."""

    return str(operation.get("source_key") or "")


def _same_size_duplicate_destination_keys(
    operations: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
) -> set[str]:
    """Return destination keys fed by multiple approved sources with matching sizes."""

    sizes_by_destination: dict[str, set[int]] = {}
    counts = Counter()
    for _, operation in operations:
        destination_key = str(operation.get("destination_key") or "")
        if not destination_key:
            continue
        size = _operation_size(operation)
        if size is None:
            continue
        counts[destination_key] += 1
        sizes_by_destination.setdefault(destination_key, set()).add(size)
    return {
        destination_key
        for destination_key, sizes in sizes_by_destination.items()
        if counts[destination_key] > 1 and len(sizes) == 1
    }


def _operation_with_duplicate_destination_allowance(
    operation: Mapping[str, Any],
    duplicate_destination_keys: set[str],
) -> Mapping[str, Any]:
    """Mark same-size duplicate destination operations for idempotent move cleanup."""

    if str(operation.get("destination_key") or "") not in duplicate_destination_keys:
        return operation
    return {
        **operation,
        "allow_existing_destination_size_match": True,
    }


def _operation_size(operation: Mapping[str, Any]) -> int | None:
    """Return an operation size as an integer when it is available."""

    value = operation.get("size")
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _rollback_result(
    operation: Mapping[str, Any],
    *,
    execute: bool,
    endpoint_url: str | None,
    aws_cli: str | None,
    runner: CommandRunner | None,
) -> dict[str, Any]:
    """Return one rollback result row, executing destination deletion when requested.

    Args:
        operation: Rollback operation from the rollback manifest.
        execute: Whether to call the AWS CLI or leave the row in dry-run status.
        endpoint_url: Optional S3-compatible endpoint URL.
        aws_cli: Optional AWS CLI executable path.
        runner: Optional command runner for tests or custom execution environments.

    Returns:
        Result row with ``dry_run``, ``deleted``, or ``failed`` status. Exceptions from the
        execution helper are captured as ``failed`` rows with an ``error`` string.
    """

    result = {
        "set_id": operation.get("set_id"),
        "source_key": operation.get("source_key"),
        "destination_key": operation.get("destination_key"),
        "status": "dry_run",
    }
    if not execute:
        return result
    try:
        execute_rollback_operation(operation, endpoint_url, aws_cli, runner)
    except Exception as exc:  # pragma: no cover - exercised through tests with runner stubs.
        return {**result, "status": "failed", "error": str(exc)}
    return {**result, "status": "deleted"}
