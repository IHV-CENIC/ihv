"""Tests for the shared sorting-candidate review contract."""

from __future__ import annotations

from ingestion.contracts.sorting_candidates import (
    SORTING_STATUS_NEEDS_REVIEW,
    require_sorting_review,
)


def test_requiring_review_blocks_automatic_sorting_and_records_the_reason() -> None:
    """A flagged set stops being auto-sortable and explains why."""

    record = {"sorting_candidate": {"status": "ready", "block_id": "F"}}

    require_sorting_review(record, "tiny capture")

    assert record["sorting_candidate"] == {
        "status": SORTING_STATUS_NEEDS_REVIEW,
        "block_id": "F",
        "reasons": ["tiny capture"],
    }


def test_repeated_reviews_keep_each_reason_once_and_preserve_order() -> None:
    """Several detectors may flag one set without stacking duplicate reasons."""

    record = {"sorting_candidate": {"status": "ready", "reasons": ["existing reason"]}}

    require_sorting_review(record, "tiny capture")
    require_sorting_review(record, "route continuation")
    require_sorting_review(record, "tiny capture")

    assert record["sorting_candidate"]["reasons"] == [
        "existing reason",
        "tiny capture",
        "route continuation",
    ]


def test_sets_without_a_sorting_candidate_are_left_untouched() -> None:
    """Stages with no automatic destination have no sorting decision to withhold."""

    record: dict[str, object] = {"relative_set_path": "F/2026-06-05/m3m/DJI_1"}

    require_sorting_review(record, "tiny capture")

    assert record == {"relative_set_path": "F/2026-06-05/m3m/DJI_1"}


def test_a_replaced_candidate_does_not_mutate_the_original_payload() -> None:
    """Report records shared between stages keep their own candidate payloads."""

    original = {"status": "ready", "reasons": []}
    record = {"sorting_candidate": original}

    require_sorting_review(record, "tiny capture")

    assert original == {"status": "ready", "reasons": []}
