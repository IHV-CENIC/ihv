"""Shared fixtures for map-ingestion review-action workflow tests."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ingestion.review.review_action_requests import ReviewActionWorkflowRequest
from test_map_ingestion_sorting_approval import intake_report


REVIEW_SHEET_HEADER = "review_action,reviewed_block_id,reviewed_by,review_notes,set_id"


@dataclass(frozen=True)
class ReviewWorkflowPaths:
    """Common file paths used by review-action workflow tests."""

    report: Path
    approval: Path
    rollback: Path
    copy_report: Path
    sheet: Path


def review_workflow_paths(tmp_path: Path) -> ReviewWorkflowPaths:
    """Return the standard review workflow paths under one temp directory."""

    return ReviewWorkflowPaths(
        report=tmp_path / "report.json",
        approval=tmp_path / "approval.json",
        rollback=tmp_path / "rollback.json",
        copy_report=tmp_path / "copy-report.json",
        sheet=tmp_path / "review-table-decisions.csv",
    )


def review_action_workflow_request(
    paths: ReviewWorkflowPaths,
    **overrides: Any,
) -> ReviewActionWorkflowRequest:
    """Return a workflow request using the standard review-action test paths."""

    kwargs: dict[str, Any] = {
        "report_path": paths.report,
        "approval_output_path": paths.approval,
        "rollback_output_path": paths.rollback,
        "copy_report_output_path": paths.copy_report,
    }
    kwargs.update(overrides)
    return ReviewActionWorkflowRequest(**kwargs)


def write_intake_report(path: Path) -> Path:
    """Write the shared compact unsorted-intake report fixture to ``path``."""

    path.write_text(json.dumps(intake_report()), encoding="utf-8")
    return path


def write_review_sheet(path: Path, rows: list[str]) -> Path:
    """Write editable review-sheet rows with the maintained CSV header."""

    path.write_text("\n".join([REVIEW_SHEET_HEADER, *rows, ""]), encoding="utf-8")
    return path
