"""Tests for operator review actions over unsorted media reports."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from map.ingestion import (
    review_action_candidate_updates,
    review_action_split_sets,
    review_action_updates,
    review_decisions,
    review_sheet_decisions,
)
from map.ingestion.review_action_requests import ReviewActionWorkflowRequest
from map.ingestion.review_action_updates import apply_review_actions
from map.ingestion.review_actions import write_review_action_workflow
from map.ingestion.review_decisions import (
    parse_block_overrides,
    parse_set_id_list,
)
from map.ingestion.review_sheet_decisions import ReviewSheetActions, parse_review_sheet
from map_ingestion_review_action_support import (
    review_action_workflow_request,
    review_workflow_paths,
    write_intake_report,
    write_review_sheet,
)
from test_map_ingestion_sorting_approval import intake_report


def _split_ready_intake_report() -> dict[str, object]:
    """Return a two-media set with verified per-route split evidence."""

    report = intake_report()
    source_set = report["sets"][0]
    files = source_set["files"]
    first_media = files[0]
    sidecar = files[1]
    first_media["role"] = "media"
    sidecar["role"] = "sidecar"
    second_path = "M3M/DJI_202603251450_001/DJI_20260325150239_0002_D.JPG"
    files.append(
        {
            "key": f"IHV_UPLOAD/_unsorted/{second_path}",
            "uri": f"s3://ihv-cenic/IHV_UPLOAD/_unsorted/{second_path}",
            "relative_path": second_path,
            "file_name": "DJI_20260325150239_0002_D.JPG",
            "role": "media",
            "size": 21,
            "etag": "etag-jpg-2",
        }
    )
    source_set["object_count"] = 3
    source_set["total_size"] = 51
    source_set["extracted_metadata"] = {
        "split_candidate": {
            "candidate": True,
            "blocks": ["H4", "H5"],
            "sections": [
                {
                    "block_id": "H4",
                    "relative_paths": [first_media["relative_path"]],
                    "route_footprint": {"target_boundary_contained": True},
                },
                {
                    "block_id": "H5",
                    "relative_paths": [second_path],
                    "route_footprint": {"target_boundary_contained": True},
                },
            ],
        }
    }
    return report


def test_review_action_mutation_owners_are_direct() -> None:
    """The coordinator should expose no mutation or split compatibility surface."""

    source = Path(review_action_updates.__file__).read_text(encoding="utf-8")

    assert review_action_updates.__all__ == ["apply_review_actions"]
    assert review_action_candidate_updates.__all__ == [
        "apply_block_override",
        "clone_review_payload",
    ]
    assert review_action_split_sets.__all__ == ["split_set_candidates"]
    assert "def _apply_block_override" not in source
    assert "def _split_set_candidates" not in source
    assert "build_split_candidate_plan" not in review_action_updates.__dict__
    assert "review_path_segment" not in review_action_updates.__dict__


def test_parse_form_inputs() -> None:
    """Dagster form text fields should accept common set-id formats."""

    assert parse_set_id_list("a\nb, c") == ["a", "b", "c"]
    assert parse_block_overrides('{"set-a": "H4"}') == {"set-a": "H4"}


def test_parse_missing_review_sheet_returns_typed_empty_actions() -> None:
    """Missing sheets should produce independent empty typed action collections."""

    assert parse_review_sheet(None) == ReviewSheetActions()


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

    assert decisions.approve_set_ids == ["m3m-2026-03-25-dji-001"]
    assert decisions.reject_set_ids == ["i360-2026-01-07-vid-022"]
    assert decisions.block_overrides == {"m3m-2026-03-25-dji-001": "H5"}
    assert decisions.review_notes["i360-2026-01-07-vid-022"] == "bad upload"


def test_parse_review_sheet_extracts_split_block_decisions(tmp_path: Path) -> None:
    """Editable review rows can request one destination copy per reviewed block."""

    sheet = write_review_sheet(
        tmp_path / "review-table-decisions.csv",
        [
            'split,"H4,H5",operator@example.com,mixed capture,m3m-2026-03-25-dji-001',
        ],
    )

    decisions = parse_review_sheet(sheet)

    assert decisions.approve_set_ids == [
        "m3m-2026-03-25-dji-001-split-h4",
        "m3m-2026-03-25-dji-001-split-h5",
    ]
    assert decisions.split_block_overrides == {"m3m-2026-03-25-dji-001": ["H4", "H5"]}
    assert decisions.block_overrides == {}


def test_parse_review_sheet_applies_set_block_and_tracks_ignore(
    tmp_path: Path,
) -> None:
    """Canonical block and ignore rows should retain their distinct effects."""

    sheet = tmp_path / "review-table-decisions.csv"
    sheet.write_text(
        "\n".join(
            [
                (
                    "review_action,reviewed_block_id,reviewed_by,review_notes,set_id,"
                    "relative_set_path,suggested_block_id"
                ),
                (
                    "set_block,H5,operator@example.com,looks right,m3m-2026-03-25-dji-001,"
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

    assert decisions.approve_set_ids == []
    assert decisions.block_overrides == {"m3m-2026-03-25-dji-001": "H5"}
    assert decisions.ignored_set_ids == ["i360-2026-01-07-vid-022"]
    assert decisions.ignored_relative_set_paths == ["I360/DCIM/Camera01/20260107_120100_022"]


@pytest.mark.parametrize(
    ("action", "reviewed_block_id"),
    [
        ("accept", "H5"),
        ("approved", "H5"),
        ("reviewed", "H5"),
        ("ignored", ""),
        ("rejected", ""),
        ("", "H5"),
        ("block_override", "H5"),
        ("override_block", "H5"),
        ("split_blocks", "H4,H5"),
        ("split_block", "H4,H5"),
        ("APPROVE", "H5"),
        (" approve ", "H5"),
    ],
)
def test_parse_review_sheet_ignores_retired_action_tokens(
    tmp_path: Path,
    action: str,
    reviewed_block_id: str,
) -> None:
    """Migration-era tokens and blank-action inference must not change decisions."""

    sheet = write_review_sheet(
        tmp_path / f"{action or 'blank'}.csv",
        [f'{action},"{reviewed_block_id}",operator@example.com,,set-a'],
    )

    decisions = parse_review_sheet(sheet)

    assert decisions.approve_set_ids == []
    assert decisions.reject_set_ids == []
    assert decisions.ignored_set_ids == []
    assert decisions.block_overrides == {}
    assert decisions.split_block_overrides == {}


def test_review_sheet_parser_source_excludes_retired_action_vocabulary() -> None:
    """Keep compatibility collections and retired action literals out of the parser."""

    source = Path("map/ingestion/review_sheet_decisions.py").read_text(encoding="utf-8")

    assert ".strip().lower()" not in source
    for collection in (
        "APPROVE_ACTIONS",
        "IGNORE_ACTIONS",
        "REJECT_ACTIONS",
        "BLOCK_OVERRIDE_ACTIONS",
        "SPLIT_ACTIONS",
        "suggested_block_id",
    ):
        assert collection not in source
    for token in (
        "accept",
        "approved",
        "reviewed",
        "ignored",
        "rejected",
        "block_override",
        "override_block",
        "split_blocks",
        "split_block",
    ):
        assert f'"{token}"' not in source


def test_review_sheet_parser_has_one_direct_owner() -> None:
    """Keep editable CSV policy out of generic direct-form decision helpers."""

    assert "parse_review_sheet" not in review_decisions.__dict__
    assert review_sheet_decisions.__all__ == ["ReviewSheetActions", "parse_review_sheet"]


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
        _split_ready_intake_report(),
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
        "IHV/SORTED/BLOCKS/H5/"
    )
    assert split_sets[1]["sorting_candidate"]["operator_review"]["action"] == "split_block"
    assert [len(item["files"]) for item in split_sets] == [2, 2]
    assert all(
        sum(file["role"] == "media" for file in item["files"]) == 1 for item in split_sets
    )
    assert all(len(item["lineage_marker_files"]) == 1 for item in split_sets)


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
    assert copy_report["operations"][0]["source_etag"] == "etag-jpg"
    assert Path(result["rollback_report_output"]).exists()


def test_write_review_action_workflow_can_approve_split_block_rows(
    tmp_path: Path,
) -> None:
    """Split decisions should approve generated split candidates for copy/tagging."""

    paths = review_workflow_paths(tmp_path)
    paths.report.write_text(json.dumps(_split_ready_intake_report()), encoding="utf-8")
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
    assert approval["summary"]["approved_generated_object_count"] == 2
    assert result["copy_report_summary"]["dry_run_generated_object_count"] == 2
    assert all(
        item["copy_tags"]["ihv:lineage-relation"] == "split"
        for candidate in approved
        for item in candidate["copy_operations"]
    )


def test_apply_review_actions_rejects_split_without_safe_media_plan() -> None:
    """An operator block list cannot revive the legacy whole-set duplication behavior."""

    with pytest.raises(ValueError, match="ready route-footprint media plan"):
        apply_review_actions(
            intake_report(),
            split_block_overrides={"m3m-2026-03-25-dji-001": ["H4", "H5"]},
        )


def test_review_action_workflow_ignores_prior_temp_reports(tmp_path: Path) -> None:
    """Stable source reports should not recurse through generated review-action outputs."""

    reports_dir = tmp_path / "reports"
    reports_dir.mkdir()
    source_report = reports_dir / "unsorted-media-intake-full.json"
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

    stable_report = reports_dir / "unsorted-media-intake-full.review-actions.json"
    recursive_outputs = list(reports_dir.glob("*.review-actions.tmp*.json"))
    assert result["summary"]["ready_candidate_count"] == 1
    assert stable_report.exists()
    assert recursive_outputs == [recursive_report]
