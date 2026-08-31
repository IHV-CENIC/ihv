"""Regression coverage for repository-wide optional text normalization."""

from __future__ import annotations

import pytest

from GIS.scripts import (
    ugcs_route_segment_values,
    ugcs_route_summary_rows,
    ugcs_route_summary_values,
)
from dashboard.thingsboard import (
    thingsboard_variable_inventory,
    thingsboard_variable_summary,
    thingsboard_variable_traversal,
)
from map.ingestion import (
    altitude_samples,
    asset_organizer,
    derivative_planning,
    derived_product_links,
    direct_odm_batch_approval,
    i360_embedded_metadata,
    report_sets,
    source_normalization,
    sorted_odm_contracts,
    sorted_odm_planning,
    sorted_odm_publication,
    sorted_odm_registration,
    stac_dataset_metadata,
    storage_locations,
    unsorted_intake_sidecar_altitude,
    value_helpers,
)
from scripts import text_values
from scripts.ihv_sorter import gps_sidecar_parsing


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


def test_sorted_unique_nonempty_strings_preserves_exact_string_values() -> None:
    """Drop only empty strings while sorting and deduplicating any string iterable."""

    values = (value for value in ["beta", "", " ", "alpha", "beta"])

    assert text_values.sorted_unique_nonempty_strings(values) == [" ", "alpha", "beta"]


def test_map_and_ugcs_consumers_use_the_repository_text_owner() -> None:
    """Keep report and CSV policy local without retaining text-normalization facades."""

    assert text_values.__all__ == [
        "ascii_alphanumeric_key",
        "sorted_unique_nonempty_strings",
        "stripped_text",
    ]
    for owner in (
        ugcs_route_segment_values,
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
        stac_dataset_metadata,
        storage_locations,
        value_helpers,
    ):
        assert owner._stripped_text is text_values.stripped_text
    assert not hasattr(value_helpers, "stripped_text")
    assert "stripped_text" not in value_helpers.__all__
    assert not hasattr(ugcs_route_summary_values, "text_cell")
    assert "text_cell" not in ugcs_route_summary_values.__all__


def test_sorted_unique_consumers_use_the_repository_text_owner() -> None:
    """Keep traversal and cell rendering local without a dashboard normalization copy."""

    for owner in (
        ugcs_route_summary_values,
        thingsboard_variable_inventory,
        thingsboard_variable_summary,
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
        unsorted_intake_sidecar_altitude,
        gps_sidecar_parsing,
    ):
        assert owner._ascii_alphanumeric_key is text_values.ascii_alphanumeric_key
    assert not hasattr(altitude_samples, "_normalize_altitude_tag")
    assert not hasattr(unsorted_intake_sidecar_altitude, "_normalize_altitude_label")
    assert not hasattr(gps_sidecar_parsing, "_normalize_csv_key")
