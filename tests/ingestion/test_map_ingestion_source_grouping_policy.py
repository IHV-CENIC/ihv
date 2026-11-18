"""Regression coverage for canonical single-block source grouping policy."""

from __future__ import annotations

from pathlib import Path

import pytest

from ingestion.sorting import single_block_source_grouping
from ingestion.sorting import single_block_source_grouping_policy


REPO_ROOT = Path(__file__).resolve().parents[2]


def test_group_key_centralizes_readiness_source_and_block_agreement() -> None:
    """Apply one eligibility contract to sorted and unsorted report shapes."""

    group_key = single_block_source_grouping_policy.single_block_group_key
    assert group_key(
        source="IPhone",
        capture_date="2026-01-07",
        block_id="H4",
        status="ready",
    ) == ("iphone", "2026-01-07", "H4")
    assert (
        group_key(
            source="iphone",
            capture_date="2026-01-07",
            block_id="H4",
            status="needs_review",
        )
        is None
    )
    assert (
        group_key(
            source="m3m",
            capture_date="2026-01-07",
            block_id="H4",
            status="ready",
        )
        is None
    )
    assert (
        group_key(
            source="iphone",
            capture_date="2026-01-07",
            block_id="H4",
            status="ready",
            assigned_block_id="H5",
        )
        is None
    )


def test_group_identity_retains_report_specific_paths_and_shared_lineage() -> None:
    """Keep distinct sorted paths while sharing group names, IDs, and lineage schema."""

    unsorted = single_block_source_grouping_policy.build_single_block_source_group(
        projection="unsorted",
        source="iphone",
        capture_date="2026-01-07",
        block_id="H 4",
        source_root="iPhone16",
    )
    sorted_group = single_block_source_grouping_policy.build_single_block_source_group(
        projection="sorted",
        source="iphone",
        capture_date="2026-01-07",
        block_id="H 4",
    )

    assert unsorted.set_name == sorted_group.set_name == "iphone-2026-01-07-h-4"
    assert (
        unsorted.group_id
        == sorted_group.group_id
        == ("iphone-2026-01-07-iphone-2026-01-07-h-4")
    )
    assert unsorted.relative_set_path == "iPhone16/2026-01-07/h-4"
    assert sorted_group.relative_set_path == ("H 4/2026-01-07/iphone/iphone-2026-01-07-h-4")
    assert unsorted.lineage_payload(
        ["iPhone16/a", "iPhone16/b"], member_set_ids=["a", "b"]
    ) == {
        "action": "group_source_media_by_day_and_block",
        "group_id": unsorted.group_id,
        "group_kind": "single_block_source_day",
        "grouped_for": "sorting_reports_moves_and_actions",
        "source": "iphone",
        "block_id": "H 4",
        "capture_date": "2026-01-07",
        "relative_set_path": "iPhone16/2026-01-07/h-4",
        "member_set_ids": ["a", "b"],
        "member_relative_set_paths": ["iPhone16/a", "iPhone16/b"],
    }


def test_group_identity_rejects_incomplete_or_unknown_projections() -> None:
    """Fail closed before an invalid projection can choose a report path or lineage label."""

    with pytest.raises(ValueError, match="source_root is required"):
        single_block_source_grouping_policy.build_single_block_source_group(
            projection="unsorted",
            source="iphone",
            capture_date="2026-01-07",
            block_id="H4",
        )
    with pytest.raises(ValueError, match="Unsupported single-block group projection future"):
        single_block_source_grouping_policy.build_single_block_source_group(
            projection="future",  # type: ignore[arg-type]
            source="iphone",
            capture_date="2026-01-07",
            block_id="H4",
        )


def test_assignment_merge_sums_evidence_and_uses_weakest_confidence() -> None:
    """Preserve grouped spatial evidence independently of either report record shape."""

    merged = single_block_source_grouping_policy.merge_single_block_assignments(
        [
            {
                "assignment_confidence": "high",
                "point_count": 2,
                "block_counts": {"H4": 2},
                "unmatched_point_count": 0,
            },
            {
                "assignment_confidence": "medium",
                "point_count": 3,
                "block_counts": {"H4": 2},
                "unmatched_point_count": 1,
            },
        ],
        block_id="H4",
    )

    assert merged == {
        "assignment_confidence": "medium",
        "assignment_method": "single_block_source_day_group",
        "block_counts": {"H4": 4},
        "block_id": "H4",
        "point_count": 5,
        "reasons": [],
        "suggested_block_id": "H4",
        "unmatched_point_count": 1,
        "member_assignment_count": 2,
    }


def test_grouping_owners_expose_direct_surfaces_and_retire_duplicate_module() -> None:
    """Keep record and policy APIs direct while the redundant former owner stays absent."""

    assert single_block_source_grouping_policy.__all__ == [
        "SingleBlockSourceGroup",
        "build_single_block_source_group",
        "merge_single_block_assignments",
        "single_block_group_key",
    ]
    assert single_block_source_grouping.__all__ == [
        "group_single_block_source_sets",
        "group_sorted_single_block_source_sets",
        "replace_grouped_file_parents",
    ]
    assert not (REPO_ROOT / "ingestion/sorted_single_block_source_grouping.py").exists()
    source = Path(single_block_source_grouping.__file__).read_text(encoding="utf-8")
    assert "single_block_source_grouping_policy import" in source
    for moved_name in single_block_source_grouping_policy.__all__:
        assert moved_name not in vars(single_block_source_grouping)
    assert "def _single_block_group_key(" not in source
    assert "def _merge_assignments(" not in source
    assert "def _slug(" not in source
    policy_source = Path(single_block_source_grouping_policy.__file__).read_text(
        encoding="utf-8"
    )
    assert "def build_sorted_single_block_source_group(" not in policy_source
    assert "def build_unsorted_single_block_source_group(" not in policy_source
