"""Compose and optionally execute review-action rollback reports.

Rollback requests remove verified destination copies from an approval-derived rollback plan;
they never delete source objects.
"""

from __future__ import annotations

from typing import Any, Mapping

from ingestion.review.review_action_s3_operations import (
    execute_rollback_operation as _execute_rollback_operation,
)
from ingestion.storage.s3_operation_reports import (
    S3OperationReportSpec,
    s3_operation_report,
)


def run_rollback_request(
    rollback_plan: Mapping[str, Any],
    *,
    trigger_rollback: bool,
    execute_rollback: bool,
    max_rollback_operations: int = 0,
    endpoint_url: str | None = None,
) -> dict[str, Any]:
    """Build a rollback report from approved destination-copy operations.

    Rollback only deletes destination copies from a rollback manifest and never deletes source
    objects. Trigger and execute flags remain separate so operators can review a dry-run report
    before enabling destructive destination-copy deletion.

    Args:
        rollback_plan: Rollback manifest produced from an approval plan.
        trigger_rollback: Whether to include selected rollback rows in the report.
        execute_rollback: Whether selected rows should call boto3 instead of staying in
            dry-run status.
        max_rollback_operations: Maximum selected operations; ``0`` means no explicit limit.
        endpoint_url: Optional S3-compatible endpoint URL.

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
        ),
    )


def _rollback_result(
    operation: Mapping[str, Any],
    *,
    execute: bool,
    endpoint_url: str | None,
) -> dict[str, Any]:
    """Return one rollback result row, executing destination deletion when requested.

    Args:
        operation: Rollback operation from the rollback manifest.
        execute: Whether to call boto3 or leave the row in dry-run status.
        endpoint_url: Optional S3-compatible endpoint URL.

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
        _execute_rollback_operation(operation, endpoint_url)
    except Exception as exc:  # pragma: no cover - exercised through fake boto3 clients.
        return {**result, "status": "failed", "error": str(exc)}
    return {**result, "status": "deleted"}


__all__ = ["run_rollback_request"]
