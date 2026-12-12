"""Tests for split-candidate threshold policy helpers."""

from __future__ import annotations

from ingestion.contracts.split_candidate_policy import SplitCandidatePolicy


def test_context_outlier_blocks_keeps_two_block_candidates_intact() -> None:
    """Two-block candidates should not discard one block as shared context."""

    policy = SplitCandidatePolicy()

    assert policy.context_outlier_blocks({"H2": 1, "N": 4}, 5) == set()


def test_context_outlier_blocks_uses_absolute_threshold_floor() -> None:
    """Small H2/H4/I runs become shared context when a third block remains."""

    policy = SplitCandidatePolicy(context_outlier_min_points=3, context_outlier_ratio=0.01)

    assert policy.context_outlier_blocks({"G": 30, "H2": 3, "N": 30}, 63) == {"H2"}


def test_context_outlier_blocks_uses_ratio_threshold_for_large_sets() -> None:
    """The ratio threshold should override the floor for larger point counts."""

    policy = SplitCandidatePolicy(context_outlier_min_points=1, context_outlier_ratio=0.1)

    assert policy.context_outlier_blocks({"G": 50, "H4": 10, "N": 40}, 100) == {"H4"}
    assert policy.context_outlier_blocks({"G": 50, "H4": 11, "N": 39}, 100) == set()


def test_dominant_field_block_requires_high_fit_and_low_spillover() -> None:
    """Only >95% field fits with <5% adjacent field spillover are suppressed."""

    policy = SplitCandidatePolicy()

    assert policy.dominant_field_block({"Cc": 491, "Cb": 5}, 500) == "Cc"
    assert policy.dominant_field_block({"Cc": 95, "Cb": 5}, 100) is None
    assert policy.dominant_field_block({"Cc": 80, "Cb": 20}, 100) is None

    tight_spillover = SplitCandidatePolicy(dominant_field_spillover_ratio=0.04)
    assert tight_spillover.dominant_field_block({"Cc": 96, "Cb": 4}, 100) is None
