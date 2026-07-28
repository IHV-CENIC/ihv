"""Tests for shared scalar normalization used by map-ingestion report owners."""

from __future__ import annotations

from map.ingestion import (
    review_table_split_rows,
    sorted_i360_validation_grouping,
    sorted_media_tag_mismatch_rows,
    sorted_media_tag_mismatch_values,
    sorted_media_tag_mismatches,
    sorted_metadata_report_payload,
    sorted_split_candidate_plan,
    spatial_best_fit,
    split_candidate_evidence,
    split_candidate_policy,
    split_candidate_sections,
    split_candidates,
    value_helpers,
)
from map.ingestion.value_helpers import (
    mapping_or_empty,
    nonnegative_int_or_none,
    positive_int_or_zero,
    report_text,
)


def test_sorted_report_value_helpers_preserve_coercion_contracts() -> None:
    """Shared report normalization should retain each former helper's edge cases."""

    mapping = {"block_id": "H4"}

    assert mapping_or_empty(mapping) is mapping
    assert mapping_or_empty(["not", "a", "mapping"]) == {}
    assert [report_text(value) for value in (None, "", "  H4  ", 0, False)] == [
        "",
        "",
        "H4",
        "",
        "",
    ]
    assert [nonnegative_int_or_none(value) for value in ("8", 3.9, 0, -2, None, "bad")] == [
        8,
        3,
        0,
        None,
        None,
        None,
    ]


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


def test_sorted_report_owners_use_direct_value_normalization() -> None:
    """Retired report-local helpers should stay owned by the shared value module."""

    assert {
        "mapping_or_empty",
        "nonnegative_int_or_none",
        "report_text",
    }.issubset(value_helpers.__all__)
    for owner in (
        sorted_i360_validation_grouping,
        sorted_metadata_report_payload,
        sorted_split_candidate_plan,
    ):
        assert owner._mapping is mapping_or_empty
        assert owner._text is report_text
    assert sorted_split_candidate_plan._positive_int is nonnegative_int_or_none
    assert sorted_media_tag_mismatch_values._positive_int is nonnegative_int_or_none
    assert sorted_media_tag_mismatch_values._text_value is report_text
    assert sorted_media_tag_mismatch_rows._mapping_value is mapping_or_empty
    assert sorted_media_tag_mismatch_rows._parse_positive_int is nonnegative_int_or_none
    assert sorted_media_tag_mismatch_rows._text_value is report_text
    assert sorted_media_tag_mismatches._mapping_value is mapping_or_empty
    assert sorted_media_tag_mismatches._text_value is report_text
    for retired_name in ("mapping_value", "positive_int", "text_value"):
        assert retired_name not in sorted_media_tag_mismatch_values.__dict__
        assert retired_name not in sorted_media_tag_mismatch_values.__all__
