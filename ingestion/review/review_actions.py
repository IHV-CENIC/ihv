"""Apply operator review decisions to unsorted-media sorting candidates.

This module bridges editable review-table decisions and the guarded copy/tagging workflow. It
binds merged decisions to candidate amendment and metadata before approval planning. It writes
approval and rollback manifests, plus dry-run or execution reports for both requests.
"""

from __future__ import annotations

from typing import Any

from ingestion.review.review_action_requests import (
    ReviewActionWorkflowRequest as _ReviewActionWorkflowRequest,
)
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from common.io.json_helpers import load_json_object, write_json
from ingestion.review.review_decisions import parse_block_overrides, parse_set_id_list
from ingestion.review.review_sheet_decisions import parse_review_sheet
from ingestion.review.review_action_copy_requests import (
    run_copy_tagging_request as _run_copy_tagging_request,
)
from ingestion.review.review_action_rollback_requests import (
    run_rollback_request as _run_rollback_request,
)
from ingestion.sorting.sorting_approval import build_sorting_rollback_plan
from ingestion.review.review_action_updates import apply_review_actions
from ingestion.review.review_action_alignment import (
    write_review_action_alignment_artifacts,
)
from ingestion.sorting.sorting_approval_workflow import write_sorting_approval_manifest


@dataclass(frozen=True)
class _Decisions:
    """Merged operator decisions consumed by review-action workflows.

    Attributes:
        approved_set_ids: Set IDs approved from the editable sheet and direct form input.
        rejected_set_ids: Set IDs rejected from the editable sheet and direct form input.
        ignored_set_ids: Set IDs excluded by editable sheet ``ignore`` actions.
        ignored_relative_set_paths: Exact relative set paths excluded by ``ignore`` actions.
        route_overrides: Reviewed set-id to UGCS route-id assignments.
        block_overrides: Reviewed set-id to block-id assignments.
        split_block_overrides: Reviewed set-id to split block IDs for mixed-block sets.
        review_notes: Reviewed set-id to operator note values.
        reviewed_by: Operator identity after direct request overrides sheet values.
        review_sheet_path: Review sheet path used for metadata output.
    """

    approved_set_ids: list[str]
    rejected_set_ids: list[str]
    ignored_set_ids: list[str]
    ignored_relative_set_paths: list[str]
    block_overrides: dict[str, str]
    split_block_overrides: dict[str, list[str]]
    review_notes: dict[str, str]
    reviewed_by: str | None
    review_sheet_path: str
    route_overrides: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_request(cls, request: _ReviewActionWorkflowRequest) -> _Decisions:
        """Return merged review decisions from a workflow request.

        Args:
            request: Review-action workflow request containing optional editable
                sheet and direct form inputs.

        Returns:
            Normalized review-action inputs ready for candidate amendment and
            approval planning.

        Raises:
            json.JSONDecodeError: If JSON block overrides cannot be parsed.
            OSError: If an existing review sheet cannot be opened or read.
            csv.Error: If the review sheet contains malformed CSV input.
        """

        sheet_actions = parse_review_sheet(request.review_sheet_path)
        return cls(
            approved_set_ids=[
                *sheet_actions.approve_set_ids,
                *parse_set_id_list(request.approve_set_ids),
            ],
            rejected_set_ids=[
                *sheet_actions.reject_set_ids,
                *parse_set_id_list(request.reject_set_ids),
            ],
            ignored_set_ids=list(sheet_actions.ignored_set_ids),
            ignored_relative_set_paths=list(sheet_actions.ignored_relative_set_paths),
            route_overrides=parse_block_overrides(request.route_overrides),
            block_overrides={
                **sheet_actions.block_overrides,
                **parse_block_overrides(request.block_overrides),
            },
            split_block_overrides=dict(sheet_actions.split_block_overrides),
            review_notes=dict(sheet_actions.review_notes),
            reviewed_by=request.reviewed_by or sheet_actions.reviewed_by or None,
            review_sheet_path=str(request.review_sheet_path or ""),
        )

    def amend(self, report: Mapping[str, Any]) -> dict[str, Any]:
        """Apply the bound decisions through the pure candidate amendment owner.

        Args:
            report: Source intake report whose candidates need review decisions.

        Returns:
            Detached amended report for approval planning.

        Raises:
            ValueError: If a requested split lacks safe per-media evidence.
        """

        return apply_review_actions(
            report,
            rejected_set_ids=self.rejected_set_ids,
            ignored_set_ids=self.ignored_set_ids,
            ignored_relative_set_paths=self.ignored_relative_set_paths,
            block_overrides=self.block_overrides,
            route_overrides=self.route_overrides,
            split_block_overrides=self.split_block_overrides,
            review_notes=self.review_notes,
            reviewed_by=self.reviewed_by,
        )

    def metadata(self) -> dict[str, Any]:
        """Return the metadata payload recorded for applied review decisions.

        Returns:
            JSON-serializable review-action metadata for Dagster and CLI reports.
        """

        return {
            "approved_set_ids": self.approved_set_ids,
            "rejected_set_ids": self.rejected_set_ids,
            "ignored_set_ids": self.ignored_set_ids,
            "ignored_relative_set_paths": self.ignored_relative_set_paths,
            "block_overrides": self.block_overrides,
            "route_overrides": self.route_overrides,
            "review_sheet_path": self.review_sheet_path,
        }


def _write_execution_reports(
    request: _ReviewActionWorkflowRequest,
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

    report_file = Path(request.report_path)
    report = load_json_object(report_file)
    inputs = _Decisions.from_request(request)
    amended_report = inputs.amend(report)
    stem = report_file.name.removesuffix(".json").split(".review-actions", 1)[0]
    amended_file = report_file.with_name(f"{stem}.review-actions.json")
    write_json(amended_file, amended_report, sort_keys=True)
    result = write_sorting_approval_manifest(
        amended_file,
        request.approval_output_path,
        approved_set_ids=inputs.approved_set_ids,
        approved_by=inputs.reviewed_by,
    )
    alignment_artifacts = write_review_action_alignment_artifacts(
        request.approval_output_path,
    )
    return {
        **result,
        **_write_execution_reports(request),
        **alignment_artifacts,
        "review_actions": inputs.metadata(),
    }
