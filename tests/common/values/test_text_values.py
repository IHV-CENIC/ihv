"""Regression coverage for repository-wide text normalization."""

from __future__ import annotations

from importlib import import_module
from importlib.util import find_spec

import pytest

from GIS.scripts import (
    ugcs_route_summary_rows,
    ugcs_route_summary_values,
)
from sensors.thingsboard import (
    thingsboard_variables,
    thingsboard_variable_traversal,
)
from ingestion.gps import altitude_samples
from ingestion.intake import asset_organizer
from ingestion.spatial import boundaries
from ingestion.workflows import derivative_planning
from ingestion.workflows import derived_product_links
from ingestion.odm import direct_odm_batch_approval
from ingestion.odm import direct_odm_batch_process_job
from ingestion.odm import direct_odm_batch_transfer_jobs
from ingestion.contracts import filename_metadata
from ingestion.media import i360_embedded_metadata
from ingestion.media import i360_stitch_job_support
from ingestion.kubernetes import kubernetes_job_identity
from ingestion.sorting.set_validation import records as sorted_set_validation
from ingestion.workflows import publish_service
from ingestion.contracts import report_sets
from ingestion.review import review_queue
from ingestion.storage import s3_media_objects
from ingestion.catalog import sensor_catalog as sensors
from ingestion.intake import single_block_source_grouping_policy
from ingestion.contracts import source_normalization
from ingestion.spatial import spatial_capture_context
from ingestion.intake import spatial_classifier
from ingestion.catalog import stac_query
from ingestion.sorting import sorted_combination_lineage
from ingestion.sorting import sorted_media_set_relations
from ingestion.sorting.mismatch import report_values as sorted_media_tag_mismatch_values
from ingestion.sorting.mismatch import report as sorted_media_tag_mismatches
from ingestion.sorting.metadata_report import merge as sorted_metadata_report_merge
from ingestion.odm import sorted_odm_contracts
from ingestion.odm import sorted_odm_planning
from ingestion.odm import sorted_odm_publication
from ingestion.odm import sorted_odm_registration
from ingestion.storage import sorted_paths
from ingestion.sorting.set_validation import duplicate_lineage as sorted_set_duplicate_lineage
from ingestion.sorting import sorted_split_candidate_plan
from ingestion.workflows import stac_registrar
from ingestion.storage import storage_locations
from ingestion.intake import unsorted_intake_paths
from ingestion.media.gps_evidence import sidecar as sidecar_gps
from ingestion.dagster import dagster_upload_watcher_snapshot, dagster_upload_watcher_state
from common.values import text_values
from ingestion.gps import gps_sidecar_parsing


COLLAPSED_TEXT_CONSUMER_MODULES = (
    "GIS.kmz.create_sensor_label_kmz",
    "GIS.kmz.kml_style_helpers",
    "GIS.kmz.kml_text_helpers",
    "common.gis.kml_tree_queries",
    "GIS.kmz.kmz_placemark_roles",
    "GIS.kmz.normalize_ihv_kmz",
    "GIS.kmz.kmz_sensor_description",
    "common.gis.coordinate_parsing",
    "GIS.scripts.enrich_sensor_sheet",
    "GIS.scripts.enrich_sensor_sheet_blocks",
    "GIS.scripts.enrich_sensor_sheet_inventory",
    "GIS.scripts.enrich_sensor_sheet_postgis",
    "GIS.scripts.enrich_sensor_sheet_reference",
    "GIS.scripts.enrich_sensor_sheet_rows",
    "GIS.scripts.generate_device_block_map",
    "GIS.kmz.se0x_names",
    "sensors.inventory.sensor_altitude_policy",
    "sensors.inventory.sensor_inventory_policy",
    "GIS.common.text_normalization",
    "GIS.scripts.ugcs_route_boundaries",
    "GIS.scripts.ugcs_route_outputs",
    "GIS.scripts.ugcs_route_sources",
    "ingestion.catalog.postgis_reference",
    "ingestion.catalog.sensor_catalog",
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, ""),
        ("", ""),
        ("  H4\tNorth\nSouth  ", "H4 North South"),
        (0, "0"),
        (False, "False"),
    ],
)
def test_collapsed_text_normalizes_whitespace(value: object, expected: str) -> None:
    """Preserve generic GIS coercion while moving ownership to the repository helper."""

    assert text_values.collapsed_text(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, ""),
        ("", ""),
        ("  H4 North  ", "H4 North"),
        (0, "0"),
        (False, "False"),
    ],
)
def test_stripped_text_normalizes_present_values(value: object, expected: str) -> None:
    """Preserve present false-like values while treating only ``None`` as absent."""

    assert text_values.stripped_text(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        ("", ""),
        ("  H4 North  ", "  H4 North  "),
        (0, "0"),
        (False, "False"),
    ],
)
def test_optional_str_preserves_present_values(value: object, expected: str | None) -> None:
    """Convert only present values without adding whitespace or false-like policy."""

    assert text_values.optional_str(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        ("", None),
        (" \t ", None),
        ("  H4 North  ", "H4 North"),
        (0, "0"),
        (False, "False"),
    ],
)
def test_optional_stripped_text_normalizes_blanks(
    value: object,
    expected: str | None,
) -> None:
    """Coerce present values while representing blank normalized text as absent."""

    assert text_values.optional_stripped_text(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        (0, None),
        (False, None),
        ("", None),
        (" \t ", None),
        ("  H4 North  ", "H4 North"),
    ],
)
def test_nonempty_string_or_none_rejects_non_strings(
    value: object,
    expected: str | None,
) -> None:
    """Retain strict provider-string validation without coercing other scalar types."""

    assert text_values.nonempty_string_or_none(value) == expected


def test_unique_stripped_texts_preserves_first_normalized_occurrence() -> None:
    """Normalize iterable values once while dropping blanks and later duplicates."""

    values = (value for value in (" first ", "", None, "second", "first", 0, " 0 "))

    assert text_values.unique_stripped_texts(values) == ["first", "second", "0"]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, ""),
        (False, ""),
        ("GPS_Altitude (m)", "gpsaltitudem"),
        ("Sony A7CR", "sonya7cr"),
        ("M\u00e1laga-42", "mlaga42"),
    ],
)
def test_ascii_alphanumeric_key_removes_non_ascii_separators(
    value: object,
    expected: str,
) -> None:
    """Preserve the former ASCII-only matching contract across heterogeneous labels."""

    assert text_values.ascii_alphanumeric_key(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, ""),
        ("", ""),
        ("  H4 / North  ", "h4-north"),
        ("M3M_2026", "m3m-2026"),
        ("---", ""),
        (0, ""),
        (42, "42"),
    ],
)
def test_identifier_slug_normalizes_false_like_ascii_values(
    value: object,
    expected: str,
) -> None:
    """Preserve stable lowercase hyphenated identities without accepting non-ASCII text."""

    assert text_values.identifier_slug(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, ""), ("", ""), ("  H4  ", "H4"), (0, ""), (False, "")],
)
def test_report_text_treats_false_like_values_as_blank(
    value: object,
    expected: str,
) -> None:
    """Keep report-specific false-like blanking distinct from present-value stripping."""

    assert text_values.report_text(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, ""),
        (0, ""),
        (False, ""),
        ("  north|west  ", "north\\|west"),
        ("path\\name", "path\\\\name"),
        ("two\nlines", "two lines"),
    ],
)
def test_markdown_report_cell_preserves_single_line_escaping(
    value: object,
    expected: str,
) -> None:
    """Keep false-like blanking plus backslash, pipe, and newline serialization exact."""

    assert text_values.markdown_report_cell(value) == expected


def test_sorted_unique_nonempty_strings_preserves_exact_string_values() -> None:
    """Drop only empty strings while sorting and deduplicating any string iterable."""

    values = (value for value in ["beta", "", " ", "alpha", "beta"])

    assert text_values.sorted_unique_nonempty_strings(values) == [" ", "alpha", "beta"]


def test_map_and_ugcs_consumers_use_the_repository_text_owner() -> None:
    """Keep report and CSV policy local without retaining text-normalization facades."""

    assert text_values.__all__ == [
        "ascii_alphanumeric_key",
        "collapsed_text",
        "identifier_slug",
        "markdown_report_cell",
        "nonempty_string_or_none",
        "optional_str",
        "optional_stripped_text",
        "report_text",
        "sorted_unique_nonempty_strings",
        "stripped_text",
        "unique_stripped_texts",
    ]
    for owner in (
        ugcs_route_summary_rows,
        asset_organizer,
        derivative_planning,
        derived_product_links,
        direct_odm_batch_approval,
        i360_embedded_metadata,
        report_sets,
        sorted_odm_contracts,
        sorted_odm_planning,
        sorted_odm_publication,
        sorted_odm_registration,
        stac_registrar,
        storage_locations,
    ):
        assert owner._stripped_text is text_values.stripped_text
    assert not hasattr(ugcs_route_summary_values, "text_cell")
    assert "text_cell" not in ugcs_route_summary_values.__all__


def test_generic_text_consumers_use_the_repository_owner() -> None:
    """Keep domain policy local without retaining a map-specific text facade."""

    assert stac_query.optional_str is text_values.optional_str
    assert s3_media_objects._optional_str is text_values.optional_str
    for owner in (dagster_upload_watcher_snapshot, dagster_upload_watcher_state):
        assert owner._optional_text is text_values.nonempty_string_or_none
    assert sorted_set_validation._optional_stripped_text is text_values.optional_stripped_text
    assert spatial_capture_context._optional_text is text_values.optional_stripped_text
    assert spatial_classifier.optional_stripped_text is text_values.optional_stripped_text
    for owner in (review_queue, publish_service):
        assert owner._unique_stripped_texts is text_values.unique_stripped_texts
    assert not hasattr(review_queue, "_dedupe")
    assert not hasattr(publish_service, "_stable_unique")


def test_collapsed_text_consumers_use_the_repository_owner() -> None:
    """Keep GIS, dashboard, and map callers direct after retiring the GIS-generic surface."""

    for module_name in COLLAPSED_TEXT_CONSUMER_MODULES:
        owner = import_module(module_name)
        assert owner._collapsed_text is text_values.collapsed_text

    text_normalization = import_module("GIS.common.text_normalization")
    assert not hasattr(text_normalization, "normalize_text")
    assert not hasattr(text_normalization, "normalize_block")


def test_sorted_unique_consumers_use_the_repository_text_owner() -> None:
    """Keep traversal and cell rendering local without a dashboard normalization copy."""

    for owner in (
        ugcs_route_summary_values,
        thingsboard_variables,
        thingsboard_variable_traversal,
    ):
        assert (
            owner._sorted_unique_nonempty_strings is text_values.sorted_unique_nonempty_strings
        )
    assert not hasattr(thingsboard_variable_traversal, "unique_strings")
    assert "unique_strings" not in thingsboard_variable_traversal.__all__


def test_matching_key_consumers_use_the_repository_text_owner() -> None:
    """Keep header, altitude, and source policy local without private regex copies."""

    for owner in (
        altitude_samples,
        source_normalization,
        sidecar_gps,
        gps_sidecar_parsing,
    ):
        assert owner._ascii_alphanumeric_key is text_values.ascii_alphanumeric_key
    assert not hasattr(altitude_samples, "_normalize_altitude_tag")
    assert not hasattr(sidecar_gps, "_normalize_altitude_label")
    assert not hasattr(gps_sidecar_parsing, "_normalize_csv_key")


def test_map_identity_consumers_use_the_repository_text_owner() -> None:
    """Keep stable identifier policy direct after retiring the map scalar facade."""

    assert find_spec("ingestion.value_helpers") is None
    for consumer in (
        boundaries,
        direct_odm_batch_process_job,
        direct_odm_batch_transfer_jobs,
        i360_stitch_job_support,
        sensors,
        single_block_source_grouping_policy,
        sorted_odm_contracts,
        sorted_paths,
        stac_registrar,
        unsorted_intake_paths,
    ):
        assert consumer._identifier_slug is text_values.identifier_slug
    assert kubernetes_job_identity.kubernetes_slug is text_values.identifier_slug
    assert "kubernetes_slug" in kubernetes_job_identity.__all__
    assert "_slug" not in sorted_odm_contracts.__dict__
    assert "_slug" not in single_block_source_grouping_policy.__dict__
    assert "DATASET_ID_RE" not in sorted_paths.__dict__
    assert "DATASET_ID_RE" not in stac_registrar.__dict__


def test_map_report_consumers_use_the_repository_text_owner() -> None:
    """Keep report traversal and Markdown policy direct on the repository text owner."""

    for consumer, attribute in (
        (filename_metadata, "_text"),
        (report_sets, "report_text"),
        (sorted_combination_lineage, "_text"),
        (sorted_media_set_relations, "_text"),
        (sorted_media_tag_mismatches, "_text_value"),
        (sorted_media_tag_mismatch_values, "_text_value"),
        (sorted_metadata_report_merge, "_text"),
        (sorted_set_duplicate_lineage, "_text"),
        (sorted_split_candidate_plan, "_text"),
    ):
        assert getattr(consumer, attribute) is text_values.report_text
    for consumer in (sorted_media_set_relations, sorted_media_tag_mismatches):
        assert consumer._markdown_cell is text_values.markdown_report_cell
    assert "_markdown" not in sorted_media_set_relations.__dict__
    for retired_name in ("mapping_value", "positive_int", "text_value"):
        assert retired_name not in sorted_media_tag_mismatch_values.__dict__
        assert retired_name not in sorted_media_tag_mismatch_values.__all__
