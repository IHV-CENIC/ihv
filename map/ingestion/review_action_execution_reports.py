"""Compose and write review-action approval execution artifacts.

Forward copy/tagging and rollback request policy live on their direct owners. This module is
the workflow artifact-composition root that loads the approval plan and writes each report.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from map.ingestion.review_action_copy_requests import (
    run_copy_tagging_request as _run_copy_tagging_request,
)
from map.ingestion.review_action_requests import ReviewActionWorkflowRequest
from map.ingestion.review_action_rollback_requests import (
    run_rollback_request as _run_rollback_request,
)
from map.ingestion.sorting_approval import build_sorting_rollback_plan
from scripts.json_helpers import load_json_object, write_json


def write_review_action_execution_reports(
    request: ReviewActionWorkflowRequest,
) -> dict[str, Any]:
    """Write rollback, copy/tagging, and rollback-execution reports.

    Args:
        request: Review-action workflow request containing manifest paths,
            execution gates, and S3 endpoint settings.

    Returns:
        Output paths and summary payloads for copy/tagging and rollback
        execution reports.

    Raises:
        OSError: If generated manifests or reports cannot be read or written.
        json.JSONDecodeError: If the approval manifest is malformed.
        ValueError: If the approval manifest is not an object.
    """

    approval = load_json_object(Path(request.approval_output_path))
    rollback = build_sorting_rollback_plan(approval)
    rollback_file = Path(request.rollback_output_path)
    write_json(rollback_file, rollback, create_parents=True, sort_keys=True)
    copy_report = _run_copy_tagging_request(
        approval,
        trigger_copy_tagging=request.trigger_copy_tagging,
        execute_copy_tagging=request.execute_copy_tagging,
        max_copy_operations=request.max_copy_operations,
        endpoint_url=request.endpoint_url,
    )
    copy_report_file = Path(request.copy_report_output_path)
    write_json(copy_report_file, copy_report, create_parents=True, sort_keys=True)
    rollback_report = _run_rollback_request(
        rollback,
        trigger_rollback=request.trigger_rollback,
        execute_rollback=request.execute_rollback,
        max_rollback_operations=request.max_rollback_operations,
        endpoint_url=request.endpoint_url,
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


__all__ = ["write_review_action_execution_reports"]
