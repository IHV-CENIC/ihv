"""Build and write operation reports for sorting review-action workflows."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from map.ingestion.review_action_requests import ReviewActionWorkflowRequest
from map.ingestion.review_action_copy_move import copy_move_report
from map.ingestion.review_action_cli_s3 import CommandRunner
from map.ingestion.review_action_s3_execution import (
    execute_rollback_operation,
)
from map.ingestion.s3_operation_reports import (
    S3OperationReportSpec,
    s3_operation_report,
)
from map.ingestion.sorting_approval import build_sorting_rollback_plan
from scripts.json_helpers import write_json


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
    return copy_move_report(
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
        endpoint_url: Optional S3-compatible endpoint URL.
        aws_cli: Optional AWS CLI executable path.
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
    except Exception as exc:  # pragma: no cover - exercised through tests with fake runners.
        return {**result, "status": "failed", "error": str(exc)}
    return {**result, "status": "deleted"}


def write_review_action_execution_reports(
    request: ReviewActionWorkflowRequest,
) -> dict[str, Any]:
    """Write rollback, copy/tagging, and rollback-execution reports.

    Args:
        request: Review-action workflow request containing manifest paths,
            execution gates, S3 endpoint settings, and optional command runner.

    Returns:
        Output paths and summary payloads for copy/tagging and rollback
        execution reports.

    Raises:
        OSError: If generated manifests or reports cannot be read or written.
        json.JSONDecodeError: If the approval manifest is malformed.
    """

    approval = json.loads(
        Path(request.approval_output_path).read_text(encoding="utf-8")
    )
    rollback = build_sorting_rollback_plan(approval)
    rollback_file = Path(request.rollback_output_path)
    write_json(rollback_file, rollback, create_parents=True, sort_keys=True)
    copy_report = run_copy_tagging_request(
        approval,
        trigger_copy_tagging=request.trigger_copy_tagging,
        execute_copy_tagging=request.execute_copy_tagging,
        max_copy_operations=request.max_copy_operations,
        endpoint_url=request.endpoint_url,
        aws_cli=request.aws_cli,
        runner=request.runner,
    )
    copy_report_file = Path(request.copy_report_output_path)
    write_json(copy_report_file, copy_report, create_parents=True, sort_keys=True)
    rollback_report = run_rollback_request(
        rollback,
        trigger_rollback=request.trigger_rollback,
        execute_rollback=request.execute_rollback,
        max_rollback_operations=request.max_rollback_operations,
        endpoint_url=request.endpoint_url,
        aws_cli=request.aws_cli,
        runner=request.runner,
    )
    rollback_report_file = Path(
        request.rollback_report_output_path
        or copy_report_file.with_name("sorting-rollback-report.json")
    )
    write_json(
        rollback_report_file,
        rollback_report,
        create_parents=True,
        sort_keys=True,
    )
    return {
        "copy_report_output": str(copy_report_file),
        "copy_report_summary": copy_report["summary"],
        "rollback_output": str(rollback_file),
        "rollback_summary": rollback["summary"],
        "rollback_report_output": str(rollback_report_file),
        "rollback_report_summary": rollback_report["summary"],
    }


__all__ = [
    "run_copy_tagging_request",
    "run_rollback_request",
    "write_review_action_execution_reports",
]
