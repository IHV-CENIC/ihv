"""Request contracts for operator review-action workflows."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from map.ingestion.review_action_s3_execution import CommandRunner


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


__all__ = ["ReviewActionWorkflowRequest"]
