"""Apply operator review decisions to unsorted-media sorting candidates.

This module bridges editable review-table decisions and the guarded copy/tagging workflow. It
delegates candidate amendments before approval planning, writes approval and rollback
manifests, and produces dry-run or execution reports for copy/tagging and rollback requests.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from map.ingestion.review_action_updates import apply_review_actions
from map.ingestion.review_decisions import (
    parse_block_overrides,
    parse_review_sheet,
    parse_set_id_list,
)
from map.ingestion.review_action_s3 import (
    CommandRunner,
    run_copy_tagging_request,
    run_rollback_request,
)
from map.ingestion.sorting_approval import (
    build_sorting_rollback_plan,
    write_sorting_approval_workflow,
)
from scripts.json_helpers import write_json


@dataclass(frozen=True)
class ReviewActionWorkflowRequest:
    """Configuration bundle for one operator review-action workflow run.

    Attributes:
        report_path: Source unsorted intake or organized report path.
        approval_output_path: Destination path for the approval manifest.
        rollback_output_path: Destination path for the rollback manifest.
        copy_report_output_path: Destination path for the copy/tagging report.
        rollback_report_output_path: Optional destination path for the rollback execution
            report. When omitted, a sibling ``sorting-rollback-report.json`` path is used.
        review_sheet_path: Optional editable decision-sheet CSV path.
        approve_set_ids: Additional set IDs to approve, as text or a sequence.
        reject_set_ids: Additional set IDs to reject, as text or a sequence.
        block_overrides: Additional set-id to block-id overrides.
        reviewed_by: Operator identity that takes precedence over sheet-level reviewer values.
        trigger_copy_tagging: Whether to build copy/tagging operation rows.
        execute_copy_tagging: Whether selected copy/tagging rows should call the AWS CLI.
        trigger_rollback: Whether to build rollback operation rows.
        execute_rollback: Whether selected rollback rows should delete destination copies.
        max_copy_operations: Maximum copy/tagging operations; ``0`` means no explicit limit.
        max_rollback_operations: Maximum rollback operations; ``0`` means no explicit limit.
        endpoint_url: Optional S3-compatible endpoint URL passed to AWS CLI helpers.
        aws_cli: Optional AWS CLI executable path.
        runner: Optional command runner used by tests and injected execution environments.
    """

    report_path: str | Path
    approval_output_path: str | Path
    rollback_output_path: str | Path
    copy_report_output_path: str | Path
    rollback_report_output_path: str | Path | None = None
    review_sheet_path: str | Path | None = None
    approve_set_ids: str | Sequence[str] | None = None
    reject_set_ids: str | Sequence[str] | None = None
    block_overrides: str | Mapping[str, Any] | None = None
    reviewed_by: str | None = None
    trigger_copy_tagging: bool = False
    execute_copy_tagging: bool = False
    trigger_rollback: bool = False
    execute_rollback: bool = False
    max_copy_operations: int = 0
    max_rollback_operations: int = 0
    endpoint_url: str | None = None
    aws_cli: str | None = None
    runner: CommandRunner | None = None


def write_review_action_workflow(
    request: ReviewActionWorkflowRequest,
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

    report_file = _resolve_report_path(Path(request.report_path))
    report = json.loads(report_file.read_text(encoding="utf-8"))
    sheet_actions = parse_review_sheet(request.review_sheet_path)
    approved_ids = [
        *sheet_actions["approve_set_ids"],
        *parse_set_id_list(request.approve_set_ids),
    ]
    rejected_ids = [
        *sheet_actions["reject_set_ids"],
        *parse_set_id_list(request.reject_set_ids),
    ]
    overrides = {
        **sheet_actions["block_overrides"],
        **parse_block_overrides(request.block_overrides),
    }
    reviewer = request.reviewed_by or sheet_actions["reviewed_by"] or None
    amended_report = apply_review_actions(
        report,
        rejected_set_ids=rejected_ids,
        block_overrides=overrides,
        split_block_overrides=sheet_actions["split_block_overrides"],
        review_notes=sheet_actions["review_notes"],
        reviewed_by=reviewer,
    )
    result = write_sorting_approval_workflow(
        _write_temp_report(report_file, amended_report),
        request.approval_output_path,
        request.rollback_output_path,
        approved_set_ids=approved_ids,
        approved_by=reviewer,
    )
    approval = json.loads(Path(request.approval_output_path).read_text(encoding="utf-8"))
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
        **result,
        "copy_report_output": str(copy_report_file),
        "copy_report_summary": copy_report["summary"],
        "rollback_report_output": str(rollback_report_file),
        "rollback_report_summary": rollback_report["summary"],
        "review_actions": {
            "approved_set_ids": approved_ids,
            "rejected_set_ids": rejected_ids,
            "block_overrides": overrides,
            "review_sheet_path": str(request.review_sheet_path or ""),
        },
    }


def _write_temp_report(report_file: Path, report: Mapping[str, Any]) -> Path:
    """Write the amended review-action report next to its source report.

    Args:
        report_file: Source report path used to derive the stable review-action filename.
        report: Amended report payload to write.

    Returns:
        Path to the generated review-action report.

    Raises:
        OSError: If the report cannot be written.
    """

    path = report_file.with_name(
        f"{_review_action_report_stem(report_file)}.review-actions.json"
    )
    write_json(path, report, sort_keys=True)
    return path


def _resolve_report_path(report_path: Path) -> Path:
    """Resolve the source report path used by the review-action workflow.

    Dagster often points at ``unsorted-media-intake-full.json`` while the actual full report is
    dated. This helper falls back to the newest dated full report and ignores previous
    review-action outputs so repeated runs do not recurse through generated artifacts.

    Args:
        report_path: Requested report path.

    Returns:
        Existing requested path, newest dated full-report path, or the original path when no
        fallback exists.
    """

    if report_path.exists():
        return report_path
    if report_path.name != "unsorted-media-intake-full.json":
        return report_path
    candidates = sorted(
        (
            path
            for path in report_path.parent.glob("unsorted-media-intake-full-*.json")
            if ".review-actions" not in path.name and ".tmp" not in path.name
        ),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    return candidates[0] if candidates else report_path


def _review_action_report_stem(report_file: Path) -> str:
    """Return a stable stem for generated review-action reports.

    Args:
        report_file: Source or generated report path.

    Returns:
        Filename stem with any previous ``.review-actions`` suffix removed.
    """

    stem = report_file.name.removesuffix(".json")
    while ".review-actions" in stem:
        stem = stem.split(".review-actions", 1)[0]
    return stem
