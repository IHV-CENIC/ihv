"""Plan and execute guarded S3 actions for reviewed map sorting decisions.

This module turns approved sorting and rollback manifests into report rows for Dagster and CLI
workflows. Copy/tagging and rollback execution are opt-in: trigger flags decide whether report
rows are generated, while execute flags decide whether the helper calls the AWS CLI. Per-object
execution failures are captured in the returned report instead of aborting the whole request.
"""

from __future__ import annotations

import os
from typing import Any, Mapping

from map.ingestion.review_action_s3_execution import (
    CommandRunner,
    execute_copy_operation,
    execute_rollback_operation,
)
from map.ingestion.s3_operation_reports import (
    S3OperationReportSpec,
    s3_operation_report,
)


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
    are returned as dry-run rows.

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
    return s3_operation_report(
        operations,
        spec=S3OperationReportSpec(
            total_count_key="approved_operation_count",
            trigger_key="trigger_copy_tagging",
            trigger=trigger_copy_tagging,
            execute_key="execute_copy_tagging",
            execute=execute_copy_tagging,
            max_operations=max_copy_operations,
            success_status="copied",
            worker_count=_copy_worker_count(execute_copy_tagging),
        ),
        build_result=lambda pair: _copy_result(
            pair[0],
            pair[1],
            execute=execute_copy_tagging,
            endpoint_url=endpoint_url,
            aws_cli=aws_cli,
            runner=runner,
        ),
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


def _copy_result(
    candidate: Mapping[str, Any],
    operation: Mapping[str, Any],
    *,
    execute: bool,
    endpoint_url: str | None,
    aws_cli: str | None,
    runner: CommandRunner | None,
) -> dict[str, Any]:
    """Return one copy/tagging result row, executing the operation when requested.

    Args:
        candidate: Approved candidate that owns the destination bucket and set metadata.
        operation: Copy operation from the approval manifest.
        execute: Whether to call the AWS CLI or leave the row in dry-run status.
        endpoint_url: Optional S3-compatible endpoint URL.
        aws_cli: Optional AWS CLI executable path.
        runner: Optional command runner for tests or custom execution environments.

    Returns:
        Result row with ``dry_run``, ``copied``, or ``failed`` status. Exceptions from the
        execution helper are captured as ``failed`` rows with an ``error`` string.
    """

    result = {
        "set_id": candidate.get("set_id"),
        "source_key": operation.get("source_key"),
        "destination_key": operation.get("destination_key"),
        "status": "dry_run",
    }
    if not execute:
        return result
    try:
        execute_copy_operation(operation, candidate, endpoint_url, aws_cli, runner)
    except Exception as exc:  # pragma: no cover - exercised through tests with runner stubs.
        return {**result, "status": "failed", "error": str(exc)}
    return {**result, "status": "copied"}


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
