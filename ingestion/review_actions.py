"""Apply operator review decisions to unsorted-media sorting candidates.

This module bridges editable review-table decisions and the guarded copy/tagging workflow. It
delegates candidate amendments before approval planning, writes approval and rollback
manifests, and produces dry-run or execution reports for copy/tagging and rollback requests.
"""

from __future__ import annotations

from typing import Any

from ingestion.review_action_requests import (
    ReviewActionWorkflowRequest as _ReviewActionWorkflowRequest,
)
from ingestion.review_action_execution_reports import (
    write_review_action_execution_reports,
)
from ingestion.review_action_inputs import (
    review_action_inputs_from_request,
    review_action_metadata,
)
from ingestion.review_action_report_files import (
    load_review_action_source_report,
    write_amended_review_action_report,
)
from ingestion.review_action_updates import apply_review_actions
from ingestion.review_action_alignment import (
    write_review_action_alignment_artifacts,
)
from ingestion.sorting_approval_workflow import write_sorting_approval_manifest


def write_review_action_workflow(
    request: _ReviewActionWorkflowRequest,
) -> dict[str, Any]:
    """Write review manifests and optional copy/tagging plus rollback reports.

    The workflow loads the source intake report, merges editable review-sheet decisions with
    direct form overrides, writes an amended temporary report, then generates approval,
    rollback, copy/tagging, and rollback-execution report artifacts.

    Args:
        request: Typed workflow settings for source reports, generated artifact paths,
            review-decision inputs, execution gates, and injected command execution.

    Returns:
        Workflow output paths, approval summary, copy/tagging report summary, rollback report
        summary, and normalized review-action inputs.

    Raises:
        json.JSONDecodeError: If report JSON or JSON block overrides cannot be parsed.
        OSError: If source reports or generated artifacts cannot be read or written.

    Examples:
        >>> result = write_review_action_workflow(
        ...     ReviewActionWorkflowRequest(
        ...         "unsorted-media-intake-full.json",
        ...         "approval.json",
        ...         "rollback.json",
        ...         "copy-report.json",
        ...         approve_set_ids="m3m-2026-03-25-dji-001",
        ...     )
        ... )
        >>> "approval_output" in result
        True
    """

    report_file, report = load_review_action_source_report(request.report_path)
    inputs = review_action_inputs_from_request(request)
    amended_report = apply_review_actions(
        report,
        rejected_set_ids=inputs.rejected_set_ids,
        ignored_set_ids=inputs.ignored_set_ids,
        ignored_relative_set_paths=inputs.ignored_relative_set_paths,
        block_overrides=inputs.block_overrides,
        route_overrides=inputs.route_overrides,
        split_block_overrides=inputs.split_block_overrides,
        review_notes=inputs.review_notes,
        reviewed_by=inputs.reviewed_by,
    )
    result = write_sorting_approval_manifest(
        write_amended_review_action_report(report_file, amended_report),
        request.approval_output_path,
        approved_set_ids=inputs.approved_set_ids,
        approved_by=inputs.reviewed_by,
    )
    alignment_artifacts = write_review_action_alignment_artifacts(
        request.approval_output_path,
    )
    return {
        **result,
        **write_review_action_execution_reports(request),
        **alignment_artifacts,
        "review_actions": review_action_metadata(inputs),
    }
