"""Tests for operator review actions over unsorted media reports."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from map.ingestion.review_action_s3 import run_copy_tagging_request, run_rollback_request
from map.ingestion.review_action_requests import ReviewActionWorkflowRequest
from map.ingestion.review_action_updates import apply_review_actions
from map.ingestion.review_actions import write_review_action_workflow
from map.ingestion.review_decisions import (
    parse_block_overrides,
    parse_review_sheet,
    parse_set_id_list,
)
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


def test_parse_form_inputs() -> None:
    """Dagster form text fields should accept common set-id formats."""

    assert parse_set_id_list("a\nb, c") == ["a", "b", "c"]
    assert parse_block_overrides('{"set-a": "H4"}') == {"set-a": "H4"}


def test_parse_review_sheet_extracts_operator_decisions(tmp_path: Path) -> None:
    """Editable review-sheet rows should become approval/rejection inputs."""

    sheet = write_review_sheet(
        tmp_path / "review-table-decisions.csv",
        [
            "approve,H5,operator@example.com,checked GIS,m3m-2026-03-25-dji-001",
            "reject,,operator@example.com,bad upload,i360-2026-01-07-vid-022",
        ],
    )

    decisions = parse_review_sheet(sheet)

    assert decisions["approve_set_ids"] == ["m3m-2026-03-25-dji-001"]
    assert decisions["reject_set_ids"] == ["i360-2026-01-07-vid-022"]
    assert decisions["block_overrides"] == {"m3m-2026-03-25-dji-001": "H5"}
    assert decisions["review_notes"]["i360-2026-01-07-vid-022"] == "bad upload"


def test_parse_review_sheet_extracts_split_block_decisions(tmp_path: Path) -> None:
    """Editable review rows can request one destination copy per reviewed block."""

    sheet = write_review_sheet(
        tmp_path / "review-table-decisions.csv",
        [
            'split,"H4,H5",operator@example.com,mixed capture,m3m-2026-03-25-dji-001',
        ],
    )

    decisions = parse_review_sheet(sheet)

    assert decisions["approve_set_ids"] == [
        "m3m-2026-03-25-dji-001-split-h4",
        "m3m-2026-03-25-dji-001-split-h5",
    ]
    assert decisions["split_block_overrides"] == {"m3m-2026-03-25-dji-001": ["H4", "H5"]}
    assert decisions["block_overrides"] == {}


def test_parse_review_sheet_accept_uses_suggested_block_and_tracks_ignore(
    tmp_path: Path,
) -> None:
    """Accept rows should approve suggested blocks and ignore rows should keep exact paths."""

    sheet = tmp_path / "review-table-decisions.csv"
    sheet.write_text(
        "\n".join(
            [
                (
                    "review_action,reviewed_block_id,reviewed_by,review_notes,set_id,"
                    "relative_set_path,suggested_block_id"
                ),
                (
                    "accept,,operator@example.com,looks right,m3m-2026-03-25-dji-001,"
                    "M3M/DJI_202603251450_001,H5"
                ),
                (
                    "ignore,,operator@example.com,not a set,i360-2026-01-07-vid-022,"
                    "I360/DCIM/Camera01/20260107_120100_022,"
                ),
                "",
            ]
        ),
        encoding="utf-8",
    )

    decisions = parse_review_sheet(sheet)

    assert decisions["approve_set_ids"] == ["m3m-2026-03-25-dji-001"]
    assert decisions["block_overrides"] == {"m3m-2026-03-25-dji-001": "H5"}
    assert decisions["ignored_set_ids"] == ["i360-2026-01-07-vid-022"]
    assert decisions["ignored_relative_set_paths"] == [
        "I360/DCIM/Camera01/20260107_120100_022"
    ]


def test_apply_review_actions_can_reject_and_override_block() -> None:
    """Operator decisions should amend candidates before approval manifests are built."""

    report = apply_review_actions(
        intake_report(),
        rejected_set_ids=["i360-2026-01-07-vid-022"],
        block_overrides={"m3m-2026-03-25-dji-001": "H5"},
        reviewed_by="operator@example.com",
    )

    ready = report["sets"][0]["sorting_candidate"]
    rejected = report["sets"][1]["sorting_candidate"]
    assert ready["block_id"] == "H5"
    assert "/H5/2026-03-25/" in ready["destination_prefix"]
    assert ready["operator_review"]["action"] == "set_block"
    assert rejected["status"] == "rejected"
    assert "operator rejected this sorting candidate" in rejected["reasons"]


def test_apply_review_actions_filters_ignored_exact_paths() -> None:
    """Ignored exact paths should be removed before approval manifests are planned."""

    report = apply_review_actions(
        intake_report(),
        ignored_relative_set_paths=["I360/DCIM/Camera01/20260107_120100_022"],
    )

    assert [item["set_id"] for item in report["sets"]] == ["m3m-2026-03-25-dji-001"]


def test_apply_review_actions_can_split_mixed_block_set() -> None:
    """Split review decisions should produce one ready candidate per reviewed block."""

    report = apply_review_actions(
        intake_report(),
        split_block_overrides={"m3m-2026-03-25-dji-001": ["H4", "H5"]},
        reviewed_by="operator@example.com",
    )

    split_sets = report["sets"][:2]
    assert [item["set_id"] for item in split_sets] == [
        "m3m-2026-03-25-dji-001-split-h4",
        "m3m-2026-03-25-dji-001-split-h5",
    ]
    assert [item["sorting_candidate"]["block_id"] for item in split_sets] == ["H4", "H5"]
    assert split_sets[1]["sorting_candidate"]["destination_prefix"].startswith(
        "IHV_UPLOAD/_sorted_data/BLOCKS/H5/"
    )
    assert split_sets[1]["sorting_candidate"]["operator_review"]["action"] == "split_block"


def test_write_review_action_workflow_writes_manifests_and_copy_report(
    tmp_path: Path,
) -> None:
    """The review workflow should produce approval, rollback, and copy reports."""

    paths = review_workflow_paths(tmp_path)
    write_intake_report(paths.report)

    result = write_review_action_workflow(
        review_action_workflow_request(
            paths,
            approve_set_ids="m3m-2026-03-25-dji-001",
            reviewed_by="operator@example.com",
            trigger_copy_tagging=True,
        )
    )

    approval = json.loads(paths.approval.read_text(encoding="utf-8"))
    copy_report = json.loads(paths.copy_report.read_text(encoding="utf-8"))
    assert result["summary"]["approved_candidate_count"] == 1
    assert approval["approval_candidates"][0]["approval"]["status"] == "approved"
    assert copy_report["summary"]["dry_run_operation_count"] == 2
    assert Path(result["rollback_report_output"]).exists()


def test_write_review_action_workflow_can_import_editable_review_sheet(
    tmp_path: Path,
) -> None:
    """The action workflow should consume edited decision-sheet rows."""

    paths = review_workflow_paths(tmp_path)
    write_intake_report(paths.report)
    write_review_sheet(
        paths.sheet,
        [
            "approve,H5,operator@example.com,checked GIS,m3m-2026-03-25-dji-001",
        ],
    )

    result = write_review_action_workflow(
        review_action_workflow_request(
            paths,
            review_sheet_path=paths.sheet,
            trigger_copy_tagging=True,
        )
    )

    approval = json.loads(paths.approval.read_text(encoding="utf-8"))
    candidate = approval["approval_candidates"][0]
    assert result["summary"]["approved_candidate_count"] == 1
    assert candidate["destination"]["prefix"].startswith("IHV_UPLOAD/_sorted_data/BLOCKS/H5/")
    assert candidate["approval"]["approved_by"] == "operator@example.com"
    script = Path(result["alignment_script_output"])
    script_text = script.read_text(encoding="utf-8")
    assert script.exists()
    assert 'case "$(basename "$PWD")" in' in script_text
    assert ": > \"$CONFLICTS\"" not in script_text
    assert "folder_structure_before.txt" in script_text
    assert "folder_structure_after.txt" in script_text
    assert 'echo "missing source: $src -> $dst" | tee -a "$CONFLICTS" >&2' in script_text
    assert 'echo "no conflicts logged"' in script_text
    assert "$SRC_BASE/_unsorted/M3M/DJI_202603251450_001" in script_text
    assert "$DST_BASE/H5/2026-03-25/m3m/DJI_202603251450_001" in script_text


def test_write_review_action_workflow_sequences_alignment_artifacts(
    tmp_path: Path,
) -> None:
    """Repeated review-action runs should not overwrite local alignment scripts."""

    paths = review_workflow_paths(tmp_path)
    write_intake_report(paths.report)
    request = review_action_workflow_request(
        paths,
        approve_set_ids="m3m-2026-03-25-dji-001",
        reviewed_by="operator@example.com",
        trigger_copy_tagging=True,
    )

    first = write_review_action_workflow(request)
    first_plan = Path(first["alignment_plan_output"])
    first_script = Path(first["alignment_script_output"])
    first_script.write_text("sentinel\n", encoding="utf-8")
    second = write_review_action_workflow(request)

    assert first_plan.name == "align_local_sorted_to_s3_plan-001.json"
    assert first_script.name == "align_local_sorted_to_s3_moves-001.sh"
    assert first_script.read_text(encoding="utf-8") == "sentinel\n"
    assert Path(second["alignment_plan_output"]).name == (
        "align_local_sorted_to_s3_plan-002.json"
    )
    assert Path(second["alignment_script_output"]).name == (
        "align_local_sorted_to_s3_moves-002.sh"
    )


def test_write_review_action_workflow_can_approve_split_block_rows(
    tmp_path: Path,
) -> None:
    """Split decisions should approve generated split candidates for copy/tagging."""

    paths = review_workflow_paths(tmp_path)
    write_intake_report(paths.report)
    write_review_sheet(
        paths.sheet,
        [
            'split,"H4,H5",operator@example.com,mixed capture,m3m-2026-03-25-dji-001',
        ],
    )

    result = write_review_action_workflow(
        review_action_workflow_request(
            paths,
            review_sheet_path=paths.sheet,
            trigger_copy_tagging=True,
        )
    )

    approval = json.loads(paths.approval.read_text(encoding="utf-8"))
    approved = [
        item
        for item in approval["approval_candidates"]
        if item["approval"]["status"] == "approved"
    ]
    assert result["summary"]["approved_candidate_count"] == 2
    assert [item["set_id"] for item in approved] == [
        "m3m-2026-03-25-dji-001-split-h4",
        "m3m-2026-03-25-dji-001-split-h5",
    ]
    assert approval["summary"]["approved_object_count"] == 4


def test_review_action_workflow_falls_back_to_latest_dated_full_report(
    tmp_path: Path,
) -> None:
    """The Dagster default report path should work with dated full reports."""

    reports_dir = tmp_path / "reports"
    reports_dir.mkdir()
    dated_report = reports_dir / "unsorted-media-intake-full-20260611.json"
    dated_report.write_text(json.dumps(intake_report()), encoding="utf-8")

    result = write_review_action_workflow(
        ReviewActionWorkflowRequest(
            reports_dir / "unsorted-media-intake-full.json",
            reports_dir / "approval.json",
            reports_dir / "rollback.json",
            reports_dir / "copy-report.json",
        )
    )

    assert result["summary"]["ready_candidate_count"] == 1


def test_review_action_workflow_ignores_prior_temp_reports(tmp_path: Path) -> None:
    """Fallback report discovery should not recurse through review-action outputs."""

    reports_dir = tmp_path / "reports"
    reports_dir.mkdir()
    source_report = reports_dir / "unsorted-media-intake-full-20260611.json"
    recursive_report = (
        reports_dir
        / "unsorted-media-intake-full-20260611.review-actions.tmp.review-actions.tmp.json"
    )
    source_report.write_text(json.dumps(intake_report()), encoding="utf-8")
    recursive_report.write_text(json.dumps({"sets": []}), encoding="utf-8")

    for _ in range(2):
        result = write_review_action_workflow(
            ReviewActionWorkflowRequest(
                reports_dir / "unsorted-media-intake-full.json",
                reports_dir / "approval.json",
                reports_dir / "rollback.json",
                reports_dir / "copy-report.json",
            )
        )

    stable_report = reports_dir / "unsorted-media-intake-full-20260611.review-actions.json"
    recursive_outputs = list(reports_dir.glob("*.review-actions.tmp*.json"))
    assert result["summary"]["ready_candidate_count"] == 1
    assert stable_report.exists()
    assert recursive_outputs == [recursive_report]


def test_copy_tagging_execution_uses_s3_preflights() -> None:
    """Executing copy/tagging should verify source ETag and destination absence."""

    calls: list[list[str]] = []

    def runner(args):
        """Record AWS CLI calls and fake copy/tagging preflight responses."""

        calls.append(list(args))
        if "head-object" in args and "_unsorted/" in args[-1]:
            return subprocess.CompletedProcess(args, 0, '{"ETag": "etag-jpg"}', "")
        if "head-object" in args:
            return subprocess.CompletedProcess(args, 1, "", "not found")
        return subprocess.CompletedProcess(args, 0, "{}", "")

    approval = {
        "approval_candidates": [
            {
                "set_id": "m3m-2026-03-25-dji-001",
                "approval": {"status": "approved"},
                "destination": {"bucket": "ihv-cenic"},
                "copy_operations": [
                    {
                        "source_key": (
                            "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/"
                            "DJI_20260325150238_0001_D.JPG"
                        ),
                        "source_etag": "etag-jpg",
                        "destination_key": "IHV_UPLOAD/_sorted_data/BLOCKS/H4/file.JPG",
                        "copy_tags": {"ihv:sorting-status": "approved"},
                    }
                ],
            }
        ]
    }

    result = run_copy_tagging_request(
        approval,
        trigger_copy_tagging=True,
        execute_copy_tagging=True,
        runner=runner,
    )

    assert result["summary"]["executed_operation_count"] == 1
    assert any("copy-object" in call for call in calls)


def test_copy_tagging_execution_treats_matching_destination_as_copied() -> None:
    """Reruns should recover when an earlier apply copied the destination already."""

    calls: list[list[str]] = []

    def runner(args):
        """Record AWS CLI calls and fake an existing matching destination."""

        calls.append(list(args))
        if "head-object" in args and "_unsorted/" in args[-1]:
            return subprocess.CompletedProcess(
                args,
                0,
                '{"ETag": "etag-jpg", "ContentLength": 20}',
                "",
            )
        if "head-object" in args:
            return subprocess.CompletedProcess(
                args,
                0,
                '{"ETag": "etag-jpg", "ContentLength": 20}',
                "",
            )
        return subprocess.CompletedProcess(args, 0, "{}", "")

    approval = {
        "approval_candidates": [
            {
                "set_id": "m3m-2026-03-25-dji-001",
                "approval": {"status": "approved"},
                "destination": {"bucket": "ihv-cenic"},
                "copy_operations": [
                    {
                        "source_key": (
                            "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/"
                            "DJI_20260325150238_0001_D.JPG"
                        ),
                        "source_etag": "etag-jpg",
                        "destination_key": "IHV_UPLOAD/_sorted_data/BLOCKS/H4/file.JPG",
                        "copy_tags": {"ihv:sorting-status": "approved"},
                    }
                ],
            }
        ]
    }

    result = run_copy_tagging_request(
        approval,
        trigger_copy_tagging=True,
        execute_copy_tagging=True,
        runner=runner,
    )

    assert result["summary"]["executed_operation_count"] == 1
    assert not any("copy-object" in call for call in calls)


def test_rollback_execution_verifies_source_and_deletes_destination() -> None:
    """Executing rollback should verify source ETag before deleting destination copies."""

    calls: list[list[str]] = []

    def runner(args):
        """Record AWS CLI calls and fake rollback preflight responses."""

        calls.append(list(args))
        if "head-object" in args and "_unsorted/" in args[-1]:
            return subprocess.CompletedProcess(args, 0, '{"ETag": "etag-jpg"}', "")
        if "head-object" in args:
            return subprocess.CompletedProcess(args, 0, '{"ETag": "dest-etag"}', "")
        return subprocess.CompletedProcess(args, 0, "{}", "")

    rollback = {
        "rollback_operations": [
            {
                "set_id": "m3m-2026-03-25-dji-001",
                "destination_uri": "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/file.JPG",
                "destination_key": "IHV_UPLOAD/_sorted_data/file.JPG",
                "source_key": (
                    "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/"
                    "DJI_20260325150238_0001_D.JPG"
                ),
                "source_etag": "etag-jpg",
            }
        ]
    }

    result = run_rollback_request(
        rollback,
        trigger_rollback=True,
        execute_rollback=True,
        runner=runner,
    )

    assert result["summary"]["executed_operation_count"] == 1
    assert any("delete-object" in call for call in calls)
