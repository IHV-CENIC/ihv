"""Tests for idempotent cross-set relation candidate collections."""

from __future__ import annotations

from ingestion.contracts import set_relation_candidates
from ingestion.contracts.set_relation_candidates import append_unique_set_candidate


def test_relation_candidate_owner_only_exports_the_append_policy() -> None:
    """Keep the shared collection owner limited to its append contract."""

    assert set_relation_candidates.__all__ == ["append_unique_set_candidate"]


def test_repeated_analysis_does_not_duplicate_one_candidate() -> None:
    """Rebuilding a report must not stack identical candidates on the same set."""

    record: dict[str, object] = {}
    candidate = {
        "block_id": "F",
        "member_set_ids": ["a", "b"],
        "combined_coverage_percent": 100.0,
    }

    for _ in range(3):
        append_unique_set_candidate(
            record,
            "combination_candidates",
            candidate,
            identity_fields=("block_id", "combination_block_id"),
        )

    assert record["extracted_metadata"] == {"combination_candidates": [candidate]}


def test_candidates_differing_in_boundary_or_members_are_both_retained() -> None:
    """Distinct boundaries and distinct member sets are separate findings."""

    record: dict[str, object] = {}
    for candidate in (
        {"block_id": "F", "member_set_ids": ["a", "b"]},
        {"block_id": "G", "member_set_ids": ["a", "b"]},
        {"block_id": "F", "member_set_ids": ["b", "c"]},
    ):
        append_unique_set_candidate(
            record,
            "combination_candidates",
            candidate,
            identity_fields=("block_id", "combination_block_id"),
        )

    stored = record["extracted_metadata"]["combination_candidates"]
    assert [(item["block_id"], item["member_set_ids"]) for item in stored] == [
        ("F", ["a", "b"]),
        ("G", ["a", "b"]),
        ("F", ["b", "c"]),
    ]


def test_identity_falls_through_to_the_next_populated_field() -> None:
    """Mixed combination-plus-split candidates identify by their combination block."""

    record: dict[str, object] = {}
    candidate = {"combination_block_id": "F", "split_block_ids": ["G"], "message": "mixed"}

    append_unique_set_candidate(
        record,
        "mixed_combination_split_candidates",
        candidate,
        identity_fields=("block_id", "combination_block_id"),
    )
    append_unique_set_candidate(
        record,
        "mixed_combination_split_candidates",
        dict(candidate, message="reworded"),
        identity_fields=("block_id", "combination_block_id"),
    )

    stored = record["extracted_metadata"]["mixed_combination_split_candidates"]
    assert [item["message"] for item in stored] == ["mixed"]


def test_appending_copies_the_candidate_and_drops_unusable_entries() -> None:
    """Stored candidates are detached copies, and non-object entries are discarded."""

    record: dict[str, object] = {
        "extracted_metadata": {
            "route_continuation_candidates": ["stale", {"route_boundary_id": "R1"}]
        }
    }
    candidate = {"route_boundary_id": "R2", "member_set_ids": ["a"]}

    append_unique_set_candidate(
        record,
        "route_continuation_candidates",
        candidate,
        identity_fields=("route_boundary_id",),
    )
    candidate["route_boundary_id"] = "mutated after the append"

    stored = record["extracted_metadata"]["route_continuation_candidates"]
    assert [item.get("route_boundary_id") for item in stored] == ["R1", "R2"]
