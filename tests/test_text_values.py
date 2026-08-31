"""Regression coverage for repository-wide optional text normalization."""

from __future__ import annotations

import pytest

from GIS.scripts import (
    ugcs_route_segment_values,
    ugcs_route_summary_rows,
    ugcs_route_summary_values,
)
from map.ingestion import (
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
)
from scripts import text_values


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


def test_map_and_ugcs_consumers_use_the_repository_text_owner() -> None:
    """Keep report and CSV policy local without retaining text-normalization facades."""

    assert text_values.__all__ == ["stripped_text"]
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
