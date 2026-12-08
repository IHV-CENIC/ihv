"""Shared fixtures for map-ingestion sorting-approval and review-action workflow tests."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ingestion.review.review_action_requests import ReviewActionWorkflowRequest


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


def intake_report() -> dict[str, object]:
    """Return a compact unsorted-intake report with one ready and one review set."""

    return {
        "schema_version": 1,
        "source": {
            "bucket": "ihv-cenic",
            "prefix": "IHV_UPLOAD/_unsorted",
            "uri": "s3://ihv-cenic/IHV_UPLOAD/_unsorted/",
        },
        "sets": [
            {
                "set_id": "m3m-2026-03-25-dji-001",
                "bucket": "ihv-cenic",
                "relative_set_path": "M3M/DJI_202603251450_001",
                "object_count": 2,
                "total_size": 30,
                "sorting_candidate": {
                    "status": "ready",
                    "destination_prefix": (
                        "IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/"
                    ),
                    "destination_uri": (
                        "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/"
                    ),
                    "block_id": "H4",
                    "capture_date": "2026-03-25",
                    "source": "m3m",
                    "set_name": "DJI_202603251450_001",
                    "reasons": [],
                },
                "files": [
                    {
                        "key": (
                            "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/"
                            "DJI_20260325150238_0001_D.JPG"
                        ),
                        "uri": (
                            "s3://ihv-cenic/IHV_UPLOAD/_unsorted/M3M/"
                            "DJI_202603251450_001/DJI_20260325150238_0001_D.JPG"
                        ),
                        "relative_path": (
                            "M3M/DJI_202603251450_001/DJI_20260325150238_0001_D.JPG"
                        ),
                        "file_name": "DJI_20260325150238_0001_D.JPG",
                        "size": 20,
                        "etag": "etag-jpg",
                    },
                    {
                        "key": (
                            "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/"
                            "DJI_20260325150238_0001_F_point0.SRT"
                        ),
                        "uri": (
                            "s3://ihv-cenic/IHV_UPLOAD/_unsorted/M3M/"
                            "DJI_202603251450_001/DJI_20260325150238_0001_F_point0.SRT"
                        ),
                        "relative_path": (
                            "M3M/DJI_202603251450_001/DJI_20260325150238_0001_F_point0.SRT"
                        ),
                        "file_name": "DJI_20260325150238_0001_F_point0.SRT",
                        "size": 10,
                        "etag": "etag-srt",
                    },
                ],
            },
            {
                "set_id": "i360-2026-01-07-vid-022",
                "relative_set_path": "I360/DCIM/Camera01/20260107_120100_022",
                "sorting_candidate": {
                    "status": "needs_review",
                    "reasons": ["no GPS sidecar or embedded media points were parsed"],
                },
                "files": [],
            },
        ],
    }


def write_intake_report(path: Path) -> Path:
    """Write the shared compact unsorted-intake report fixture to ``path``."""

    path.write_text(json.dumps(intake_report()), encoding="utf-8")
    return path


def write_review_sheet(path: Path, rows: list[str]) -> Path:
    """Write editable review-sheet rows with the maintained CSV header."""

    path.write_text("\n".join([REVIEW_SHEET_HEADER, *rows, ""]), encoding="utf-8")
    return path
