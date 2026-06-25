"""Tests for operator review actions over unsorted media reports."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from map.ingestion.review_action_s3 import run_copy_tagging_request, run_rollback_request
from map.ingestion.review_action_requests import ReviewActionWorkflowRequest
from map.ingestion.review_action_updates import apply_review_actions
from map.ingestion.review_actions import write_review_action_workflow
from map.ingestion.review_decisions import (
    parse_block_overrides,
    parse_review_sheet,
    parse_set_id_list,
)
from map_ingestion_review_action_support import (
    review_action_workflow_request,
    review_workflow_paths,
    write_intake_report,
    write_review_sheet,
)
from test_map_ingestion_sorting_approval import intake_report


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
    assert copy_report["operations"][0]["source_etag"] == "etag-jpg"
    assert Path(result["rollback_report_output"]).exists()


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


def test_copy_tagging_execution_uses_s3_preflights(monkeypatch) -> None:
    """Executing copy/tagging should verify copies and delete accepted sources."""

    monkeypatch.setenv("S3_ENDPOINT_URL", "https://s3.example.test")
    calls: list[list[str]] = []
    copied_destinations: set[str] = set()
    deleted_sources: set[str] = set()
    source_key = (
        "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/"
        "DJI_20260325150238_0001_D.JPG"
    )
    destination_key = "IHV_UPLOAD/_sorted_data/BLOCKS/H4/file.JPG"

    def runner(args):
        """Record AWS CLI calls and fake copy/tagging preflight responses."""

        calls.append(list(args))
        key = args[args.index("--key") + 1]
        if "head-object" in args and key == source_key:
            if key in deleted_sources:
                return subprocess.CompletedProcess(args, 1, "", "not found")
            return subprocess.CompletedProcess(
                args,
                0,
                '{"ETag": "etag-jpg", "ContentLength": 20}',
                "",
            )
        if "head-object" in args:
            if key in copied_destinations:
                return subprocess.CompletedProcess(
                    args,
                    0,
                    '{"ETag": "etag-jpg", "ContentLength": 20}',
                    "",
                )
            return subprocess.CompletedProcess(args, 1, "", "not found")
        if "copy-object" in args:
            copied_destinations.add(key)
            return subprocess.CompletedProcess(args, 0, "{}", "")
        if "delete-object" in args:
            deleted_sources.add(key)
            return subprocess.CompletedProcess(args, 0, "{}", "")
        return subprocess.CompletedProcess(args, 0, "{}", "")

    approval = {
        "approval_candidates": [
            {
                "set_id": "m3m-2026-03-25-dji-001",
                "approval": {"status": "approved"},
                "destination": {"bucket": "ihv-cenic"},
                "copy_operations": [
                    {
                        "source_key": source_key,
                        "source_etag": "etag-jpg",
                        "destination_key": destination_key,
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
    assert result["summary"]["moved_operation_count"] == 1
    assert any(
        "--endpoint-url" in call and "https://s3.example.test" in call for call in calls
    )
    assert any("copy-object" in call for call in calls)
    assert any("delete-object" in call and source_key in call for call in calls)
    assert result["operations"][0]["status"] == "moved"


def test_copy_tagging_execution_treats_matching_destination_as_move_ready() -> None:
    """Reruns should delete the source when an earlier apply already copied it."""

    calls: list[list[str]] = []
    deleted_sources: set[str] = set()
    source_key = (
        "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/"
        "DJI_20260325150238_0001_D.JPG"
    )
    destination_key = "IHV_UPLOAD/_sorted_data/BLOCKS/H4/file.JPG"

    def runner(args):
        """Record AWS CLI calls and fake an existing matching destination."""

        calls.append(list(args))
        key = args[args.index("--key") + 1]
        if "head-object" in args and key == source_key:
            if key in deleted_sources:
                return subprocess.CompletedProcess(args, 1, "", "not found")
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
        if "delete-object" in args:
            deleted_sources.add(key)
            return subprocess.CompletedProcess(args, 0, "{}", "")
        return subprocess.CompletedProcess(args, 0, "{}", "")

    approval = {
        "approval_candidates": [
            {
                "set_id": "m3m-2026-03-25-dji-001",
                "approval": {"status": "approved"},
                "destination": {"bucket": "ihv-cenic"},
                "copy_operations": [
                    {
                        "source_key": source_key,
                        "source_etag": "etag-jpg",
                        "destination_key": destination_key,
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
    assert result["summary"]["moved_operation_count"] == 1
    assert not any("copy-object" in call for call in calls)
    assert any("delete-object" in call and source_key in call for call in calls)


def test_copy_tagging_execution_is_idempotent_after_source_move() -> None:
    """Reruns should succeed when the source is gone but the destination matches."""

    calls: list[list[str]] = []
    source_key = (
        "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/"
        "DJI_20260325150238_0001_D.JPG"
    )

    def runner(args):
        """Record AWS CLI calls and fake an already-moved source object."""

        calls.append(list(args))
        key = args[args.index("--key") + 1]
        if "head-object" in args and key == source_key:
            return subprocess.CompletedProcess(args, 1, "", "not found")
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
                        "source_key": source_key,
                        "source_etag": "etag-jpg",
                        "destination_key": "IHV_UPLOAD/_sorted_data/BLOCKS/H4/file.JPG",
                        "size": 20,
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
    assert result["summary"]["source_already_absent_operation_count"] == 1
    assert result["operations"][0]["source_delete_status"] == "already_absent"
    assert not any("delete-object" in call for call in calls)


def test_copy_tagging_deletes_duplicate_source_after_all_destinations() -> None:
    """Split-style duplicate source keys should be deleted once after every copy."""

    calls: list[list[str]] = []
    copied_destinations: set[str] = set()
    deleted_sources: set[str] = set()
    source_key = (
        "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/"
        "DJI_20260325150238_0001_D.JPG"
    )

    def runner(args):
        """Record AWS CLI calls for a duplicate-source move group."""

        calls.append(list(args))
        key = args[args.index("--key") + 1]
        if "head-object" in args and key == source_key:
            if key in deleted_sources:
                return subprocess.CompletedProcess(args, 1, "", "not found")
            return subprocess.CompletedProcess(
                args,
                0,
                '{"ETag": "etag-jpg", "ContentLength": 20}',
                "",
            )
        if "head-object" in args:
            if key in copied_destinations:
                return subprocess.CompletedProcess(
                    args,
                    0,
                    '{"ETag": "etag-jpg", "ContentLength": 20}',
                    "",
                )
            return subprocess.CompletedProcess(args, 1, "", "not found")
        if "copy-object" in args:
            copied_destinations.add(key)
            return subprocess.CompletedProcess(args, 0, "{}", "")
        if "delete-object" in args:
            deleted_sources.add(key)
            return subprocess.CompletedProcess(args, 0, "{}", "")
        return subprocess.CompletedProcess(args, 0, "{}", "")

    approval = {
        "approval_candidates": [
            {
                "set_id": "m3m-2026-03-25-dji-001-split-h4",
                "approval": {"status": "approved"},
                "destination": {"bucket": "ihv-cenic"},
                "copy_operations": [
                    {
                        "source_key": source_key,
                        "source_etag": "etag-jpg",
                        "destination_key": "IHV_UPLOAD/_sorted_data/BLOCKS/H4/file.JPG",
                        "copy_tags": {"ihv:sorting-status": "approved"},
                    }
                ],
            },
            {
                "set_id": "m3m-2026-03-25-dji-001-split-h5",
                "approval": {"status": "approved"},
                "destination": {"bucket": "ihv-cenic"},
                "copy_operations": [
                    {
                        "source_key": source_key,
                        "source_etag": "etag-jpg",
                        "destination_key": "IHV_UPLOAD/_sorted_data/BLOCKS/H5/file.JPG",
                        "copy_tags": {"ihv:sorting-status": "approved"},
                    }
                ],
            },
        ]
    }

    result = run_copy_tagging_request(
        approval,
        trigger_copy_tagging=True,
        execute_copy_tagging=True,
        runner=runner,
    )

    copy_indexes = [index for index, call in enumerate(calls) if "copy-object" in call]
    delete_indexes = [index for index, call in enumerate(calls) if "delete-object" in call]
    assert result["summary"]["moved_operation_count"] == 2
    assert len(copy_indexes) == 2
    assert len(delete_indexes) == 1
    assert delete_indexes[0] > max(copy_indexes)


def test_copy_tagging_deletes_same_size_duplicate_destination_source() -> None:
    """Duplicate source folders can share one sorted destination with the same size."""

    calls: list[list[str]] = []
    deleted_sources: set[str] = set()
    primary_source = "IHV_UPLOAD/_unsorted/Mini/2026-1-8/DCIM/DJI_001/file.MP4"
    duplicate_source = "IHV_UPLOAD/_unsorted/Mini/2026-01-08/DCIM/DJI_001/file.MP4"
    destination_key = "IHV_UPLOAD/_sorted_data/BLOCKS/I/2026-01-08/mini/DJI_001/file.MP4"

    def runner(args):
        """Record AWS CLI calls for duplicate source folders targeting one destination."""

        calls.append(list(args))
        key = args[args.index("--key") + 1]
        if "head-object" in args and key in {primary_source, duplicate_source}:
            if key in deleted_sources:
                return subprocess.CompletedProcess(args, 1, "", "not found")
            etag = "etag-primary" if key == primary_source else "etag-duplicate"
            return subprocess.CompletedProcess(
                args,
                0,
                f'{{"ETag": "{etag}", "ContentLength": 100}}',
                "",
            )
        if "head-object" in args:
            return subprocess.CompletedProcess(
                args,
                0,
                '{"ETag": "etag-primary", "ContentLength": 100}',
                "",
            )
        if "delete-object" in args:
            deleted_sources.add(key)
            return subprocess.CompletedProcess(args, 0, "{}", "")
        return subprocess.CompletedProcess(args, 0, "{}", "")

    approval = {
        "approval_candidates": [
            {
                "set_id": "mini-primary",
                "approval": {"status": "approved"},
                "destination": {"bucket": "ihv-cenic"},
                "copy_operations": [
                    {
                        "source_key": primary_source,
                        "source_etag": "etag-primary",
                        "destination_key": destination_key,
                        "size": 100,
                        "copy_tags": {"ihv:sorting-status": "approved"},
                    }
                ],
            },
            {
                "set_id": "mini-duplicate",
                "approval": {"status": "approved"},
                "destination": {"bucket": "ihv-cenic"},
                "copy_operations": [
                    {
                        "source_key": duplicate_source,
                        "source_etag": "etag-duplicate",
                        "destination_key": destination_key,
                        "size": 100,
                        "copy_tags": {"ihv:sorting-status": "approved"},
                    }
                ],
            },
        ]
    }

    result = run_copy_tagging_request(
        approval,
        trigger_copy_tagging=True,
        execute_copy_tagging=True,
        runner=runner,
    )

    assert result["summary"]["moved_operation_count"] == 2
    assert result["summary"]["source_deleted_operation_count"] == 2
    assert {item["source_key"] for item in result["operations"]} == {
        primary_source,
        duplicate_source,
    }
    assert any(
        item.get("destination_state") == "existing_same_size_destination"
        for item in result["operations"]
    )
    assert any("delete-object" in call and duplicate_source in call for call in calls)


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
