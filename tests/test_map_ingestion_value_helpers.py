"""Tests for shared scalar normalization used by map-ingestion report owners."""

from __future__ import annotations

from map.ingestion import (
    review_table_split_rows,
    spatial_best_fit,
    split_candidate_evidence,
    split_candidate_policy,
    split_candidate_sections,
    split_candidates,
    value_helpers,
)
from map.ingestion.value_helpers import positive_int_or_zero


def test_positive_int_or_zero_rejects_invalid_nonpositive_values() -> None:
    """Count normalization should never promote malformed payload values."""

    assert [positive_int_or_zero(value) for value in ("8", 3.9, 0, -2, None, "bad")] == [
        8,
        3,
        0,
        0,
        0,
        0,
    ]


def test_split_and_spatial_owners_use_the_shared_zero_clamping_parser() -> None:
    """Regression-proof the direct scalar owner across every former local helper."""

    owners = (
        review_table_split_rows,
        spatial_best_fit,
        split_candidate_evidence,
        split_candidate_policy,
        split_candidate_sections,
        split_candidates,
    )

    assert "positive_int_or_zero" in value_helpers.__all__
    for owner in owners:
        assert owner._positive_int is positive_int_or_zero
