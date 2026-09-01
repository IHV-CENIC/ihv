"""Tests for shared scalar normalization used by map-ingestion report owners."""

from __future__ import annotations

from map.ingestion import (
    boundaries,
    dagster_cluster_smoke_payloads,
    dagster_guidance,
    dagster_media_report_previews,
    dagster_registration_preview,
    dagster_validation_preview,
    direct_odm_batch_process_job,
    direct_odm_batch_transfer_jobs,
    direct_odm_batch_profiles,
    filename_metadata,
    i360_stitch_job_support,
    kubernetes_job_identity,
    review_table_split_rows,
    review_queue,
    sensors,
    single_block_source_grouping,
    single_block_source_grouping_policy,
    sorting_candidates,
    sorted_odm_contracts,
    sorted_paths,
    sorted_media_set_relations,
    sorted_media_tag_mismatch_rows,
    sorted_media_tag_mismatch_values,
    sorted_media_tag_mismatches,
    sorted_metadata_report_merge,
    sorted_metadata_report_payload,
    sorted_split_candidate_plan,
    sorted_split_media_assignment,
    spatial_best_fit,
    spatial_capture_context,
    spatial_set_relations,
    split_candidate_policy,
    split_candidate_routes,
    split_candidate_sections,
    split_candidates,
    stac_dataset_metadata,
    publish_service,
    unsorted_intake_paths,
    value_helpers,
)
from map.ingestion.value_helpers import (
    identifier_slug,
    markdown_report_cell,
    mapping_or_empty,
    nonempty_string_or_none,
    nonnegative_int_or_none,
    optional_stripped_text,
    percentage_or_zero,
    positive_int_or_zero,
    report_text,
    unique_stripped_texts,
)


def test_map_identity_owners_share_ascii_slug_normalization() -> None:
    """Keep stable ID policy local while sharing the exact slugging primitive."""

    assert [
        identifier_slug(value)
        for value in (None, "", "  H4 / North  ", "M3M_2026", "---", 0, 42)
    ] == ["", "", "h4-north", "m3m-2026", "", "", "42"]
    assert "identifier_slug" in value_helpers.__all__
    for owner in (
        boundaries,
        direct_odm_batch_process_job,
        direct_odm_batch_transfer_jobs,
        i360_stitch_job_support,
        sensors,
        single_block_source_grouping_policy,
        sorted_odm_contracts,
        sorted_paths,
        stac_dataset_metadata,
        unsorted_intake_paths,
    ):
        assert owner._identifier_slug is identifier_slug
    assert kubernetes_job_identity.kubernetes_slug is identifier_slug
    assert "kubernetes_slug" in kubernetes_job_identity.__all__
    assert "_slug" not in sorted_odm_contracts.__dict__
    assert "_slug" not in single_block_source_grouping_policy.__dict__
    assert "DATASET_ID_RE" not in sorted_paths.__dict__
    assert "DATASET_ID_RE" not in stac_dataset_metadata.__dict__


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
    assert [nonempty_string_or_none(value) for value in (" H4 ", "", 0, None)] == [
        "H4",
        None,
        None,
        None,
    ]


def test_sorted_derivative_reports_share_markdown_cell_escaping() -> None:
    """Keep identical Markdown serialization on one direct value owner."""

    assert [
        markdown_report_cell(value)
        for value in (None, "", 0, False, "  north|west  ", "path\\name", "two\nlines")
    ] == ["", "", "", "", "north\\|west", "path\\\\name", "two lines"]
    assert "markdown_report_cell" in value_helpers.__all__
    assert sorted_media_set_relations._markdown_cell is markdown_report_cell
    assert sorted_media_tag_mismatches._markdown_cell is markdown_report_cell
    assert "_markdown" not in sorted_media_set_relations.__dict__


def test_direct_odm_profiles_share_nonnegative_inventory_normalization() -> None:
    """Keep resource tiers local while sharing loose inventory-value parsing."""

    assert direct_odm_batch_profiles._nonnegative_int is nonnegative_int_or_none


def test_spatial_capture_context_shares_optional_text_normalization() -> None:
    """Keep capture policy local while sharing loose optional text parsing."""

    assert spatial_capture_context._optional_text is optional_stripped_text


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


def test_unique_stripped_texts_preserves_first_normalized_occurrence() -> None:
    """Normalize iterable values once while dropping blanks and later duplicates."""

    values = (value for value in (" first ", "", None, "second", "first", 0, " 0 "))

    assert unique_stripped_texts(values) == ["first", "second", "0"]


def test_review_and_publish_owners_share_ordered_text_normalization() -> None:
    """Keep workflow policy local while retiring duplicate normalization loops."""

    assert "unique_stripped_texts" in value_helpers.__all__
    assert review_queue._unique_stripped_texts is unique_stripped_texts
    assert publish_service._unique_stripped_texts is unique_stripped_texts
    assert not hasattr(review_queue, "_dedupe")
    assert not hasattr(publish_service, "_stable_unique")


def test_percentage_or_zero_preserves_guarded_report_rounding() -> None:
    """Percentage normalization should retain one-decimal output and the zero fallback."""

    assert percentage_or_zero(3, 8) == 37.5
    assert percentage_or_zero(1, 3) == 33.3
    assert percentage_or_zero(4, 0) == 0.0
    assert percentage_or_zero(4, -2) == 0.0


def test_split_and_spatial_owners_use_the_shared_zero_clamping_parser() -> None:
    """Regression-proof the direct scalar owner across every former local helper."""

    owners = (
        review_table_split_rows,
        spatial_best_fit,
        filename_metadata,
        split_candidate_policy,
        split_candidate_sections,
        split_candidates,
    )

    assert "positive_int_or_zero" in value_helpers.__all__
    for owner in owners:
        assert owner._positive_int is positive_int_or_zero


def test_split_and_spatial_owners_use_shared_percentage_rounding() -> None:
    """Retired local percentage helpers should stay on the direct scalar owner."""

    assert "percentage_or_zero" in value_helpers.__all__
    for owner in (spatial_best_fit, split_candidate_sections, split_candidates):
        assert owner._percent is percentage_or_zero
    assert sorted_media_tag_mismatch_values._percentage_or_zero is percentage_or_zero


def test_sorted_report_owners_use_direct_value_normalization() -> None:
    """Retired report-local helpers should stay owned by the shared value module."""

    assert {
        "mapping_or_empty",
        "nonnegative_int_or_none",
        "report_text",
    }.issubset(value_helpers.__all__)
    for owner in (
        sorted_metadata_report_merge,
        sorted_split_candidate_plan,
        sorted_split_media_assignment,
    ):
        assert owner._mapping is mapping_or_empty
        assert owner._text is report_text
    assert single_block_source_grouping._mapping is mapping_or_empty
    assert (
        "merge_sorted_metadata_report_payloads" not in sorted_metadata_report_payload.__dict__
    )
    assert sorted_split_media_assignment._positive_int is nonnegative_int_or_none
    assert "_positive_int" not in sorted_split_candidate_plan.__dict__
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


def test_spatial_owners_use_direct_mapping_normalization() -> None:
    """Report and spatial owners should reuse the canonical malformed-mapping guard."""

    for owner in (
        review_table_split_rows,
        single_block_source_grouping_policy,
        sorting_candidates,
        spatial_set_relations,
        split_candidate_routes,
        split_candidates,
    ):
        assert owner._mapping is mapping_or_empty
    assert "_shared_context" not in review_table_split_rows.__dict__


def test_dagster_previews_use_direct_mapping_normalization() -> None:
    """Keep read-only nested report traversal on the malformed-mapping guard."""

    for owner in (
        dagster_cluster_smoke_payloads,
        dagster_guidance,
        dagster_media_report_previews,
        dagster_registration_preview,
        dagster_validation_preview,
    ):
        assert owner._mapping is mapping_or_empty
