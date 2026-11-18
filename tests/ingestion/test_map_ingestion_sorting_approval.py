"""Tests for sorting approval and rollback manifest generation."""

from __future__ import annotations

import copy
from importlib.util import find_spec
import json

from ingestion.review import review_action_alignment
from ingestion.review import review_action_copy_requests
from ingestion.sorting import sorting_approval
from ingestion.sorting import sorting_approval_candidates
from ingestion.sorting import sorting_approval_workflow
from ingestion.sorting import sorting_rollback_operations
from ingestion.sorting.sorting_approval import (
    build_sorting_approval_plan,
    build_sorting_rollback_plan,
)
from ingestion.sorting.sorting_approval_workflow import write_sorting_approval_workflow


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


def test_sorting_approval_plan_defaults_ready_sets_to_pending() -> None:
    """Ready sorting candidates still require explicit operator approval."""

    plan = build_sorting_approval_plan(
        intake_report(),
        report_uri="/reports/unsorted-media-intake-full.json",
        generated_at="2026-06-11T12:00:00+00:00",
    )

    assert plan["summary"] == {
        "approved_candidate_count": 0,
        "approved_generated_object_count": 0,
        "approved_object_count": 0,
        "pending_candidate_count": 1,
        "ready_candidate_count": 1,
        "skipped_set_count": 1,
    }
    candidate = plan["approval_candidates"][0]
    assert candidate["approval"] == {
        "approved_at": None,
        "approved_by": None,
        "status": "pending",
    }
    assert candidate["copy_operations"][0]["destination_key"] == (
        "IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/DJI_20260325150238_0001_D.JPG"
    )
    assert plan["skipped_sets"] == [
        {
            "set_id": "i360-2026-01-07-vid-022",
            "relative_set_path": "I360/DCIM/Camera01/20260107_120100_022",
            "sorting_status": "needs_review",
            "reasons": ["no GPS sidecar or embedded media points were parsed"],
        }
    ]


def test_sorting_rollback_plan_includes_only_approved_copy_operations() -> None:
    """Rollback manifests delete approved destination copies without touching sources."""

    approval = build_sorting_approval_plan(
        intake_report(),
        approved_set_ids=["m3m-2026-03-25-dji-001"],
        approved_by="operator@example.com",
        generated_at="2026-06-11T12:00:00+00:00",
    )
    rollback = build_sorting_rollback_plan(
        approval,
        generated_at="2026-06-11T12:05:00+00:00",
    )

    assert approval["summary"]["approved_object_count"] == 2
    assert rollback["summary"] == {
        "approved_candidate_count": 1,
        "rollback_operation_count": 2,
    }
    assert rollback["safety"]["delete_source_objects"] is False
    assert rollback["rollback_operations"][0]["action"] == "delete_destination_copy"
    assert rollback["rollback_operations"][0]["source_etag"] == "etag-jpg"


def test_sorting_approval_plan_marks_duplicate_set_ids() -> None:
    """Duplicate ready set IDs should carry manifest metadata and S3 copy tags."""

    report = copy.deepcopy(intake_report())
    duplicate = copy.deepcopy(report["sets"][0])
    duplicate["relative_set_path"] = "M3M/DJI_202603251450_002"
    report["sets"].insert(1, duplicate)

    plan = build_sorting_approval_plan(
        report,
        approved_set_ids=["m3m-2026-03-25-dji-001"],
        approved_by="operator@example.com",
        generated_at="2026-06-11T12:00:00+00:00",
    )

    candidates = plan["approval_candidates"]
    assert [item["approval"]["status"] for item in candidates] == ["approved", "approved"]
    assert [item["metadata"]["duplicate_set_index"] for item in candidates] == [1, 2]
    assert {item["metadata"]["duplicate_set_count"] for item in candidates} == {2}
    assert {item["metadata"]["duplicate_set_same_block"] for item in candidates} == {True}
    assert {item["metadata"]["duplicate_set_block_id"] for item in candidates} == {"H4"}
    assert {item["metadata"]["duplicate_classification"] for item in candidates} == {
        "true_duplicate_candidate"
    }
    tags = candidates[0]["copy_operations"][0]["copy_tags"]
    assert tags["ihv:duplicate-set-id"] == "m3m-2026-03-25-dji-001"
    assert tags["ihv:duplicate-set-index"] == "1"
    assert tags["ihv:duplicate-set-count"] == "2"
    assert tags["ihv:duplicate-same-block"] == "true"
    assert tags["ihv:duplicate-classification"] == "true_duplicate_candidate"


def test_write_sorting_approval_workflow(tmp_path) -> None:
    """The CLI helper writes both approval and rollback JSON files."""

    report_path = tmp_path / "report.json"
    approval_path = tmp_path / "approval.json"
    rollback_path = tmp_path / "rollback.json"
    report_path.write_text(json.dumps(intake_report()), encoding="utf-8")

    result = write_sorting_approval_workflow(
        report_path,
        approval_path,
        rollback_path,
        approved_set_ids=["m3m-2026-03-25-dji-001"],
        approved_by="operator@example.com",
    )

    approval = json.loads(approval_path.read_text(encoding="utf-8"))
    rollback = json.loads(rollback_path.read_text(encoding="utf-8"))
    assert result["approval_output"] == str(approval_path)
    assert approval["approval_candidates"][0]["approval"]["status"] == "approved"
    assert rollback["summary"]["rollback_operation_count"] == 2


def test_approved_candidate_selection_has_one_ordered_owner() -> None:
    """Share exact approved-status filtering without changing manifest order."""

    first = {"set_id": "set-a", "approval": {"status": "approved"}}
    pending = {"set_id": "set-b", "approval": {"status": "pending"}}
    missing = {"set_id": "set-c"}
    last = {"set_id": "set-d", "approval": {"status": "approved"}}

    assert sorting_approval_candidates.approved_candidates(
        [first, pending, missing, last]
    ) == [first, last]
    assert (
        sorting_approval._approved_candidates
        is sorting_approval_candidates.approved_candidates
    )
    assert (
        review_action_alignment._approved_candidates
        is sorting_approval_candidates.approved_candidates
    )
    assert (
        review_action_copy_requests._approved_candidates
        is sorting_approval_candidates.approved_candidates
    )


def test_sorting_operation_owners_have_direct_surfaces() -> None:
    """Keep plan, workflow, forward-copy, and rollback owners directly surfaced."""

    assert find_spec("ingestion.sorting_approval_operations") is None
    assert sorting_approval.__all__ == [
        "build_sorting_approval_plan",
        "build_sorting_rollback_plan",
    ]
    assert sorting_approval_workflow.__all__ == [
        "write_sorting_approval_manifest",
        "write_sorting_approval_workflow",
    ]
    for name in sorting_approval_workflow.__all__:
        assert not hasattr(sorting_approval, name)
    for name in sorting_approval.__all__:
        assert not hasattr(sorting_approval_workflow, name)
    assert sorting_approval_candidates.__all__ == [
        "approved_candidates",
        "build_approval_candidates",
        "build_skipped_sets",
    ]
    assert sorting_rollback_operations.__all__ == ["build_rollback_operations"]
    assert not hasattr(sorting_approval_candidates, "build_rollback_operations")
    for name in (
        "approved_candidates",
        "build_approval_candidates",
        "build_skipped_sets",
    ):
        assert not hasattr(sorting_rollback_operations, name)
