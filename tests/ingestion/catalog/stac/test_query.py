"""Tests for the normalized local STAC query contract."""

from __future__ import annotations

from importlib import import_module

from ingestion.catalog.stac.query import CatalogSearchQuery, query_payload


def test_query_payload_round_trips_normalized_filters() -> None:
    """Query normalization should retain supported filters in JSON-friendly form."""

    query = CatalogSearchQuery.from_mapping(
        {
            "bbox": [-122.9, 38.4, -122.8, 38.5],
            "start_time": "2026-03-18T00:00:00Z",
            "processing_state": "registered",
        }
    )

    assert query.bbox == (-122.9, 38.4, -122.8, 38.5)
    assert query_payload(query) == {
        "bbox": [-122.9, 38.4, -122.8, 38.5],
        "start_time": "2026-03-18T00:00:00Z",
        "processing_state": "registered",
    }


def test_stac_search_owner_does_not_reexport_query_contract() -> None:
    """Record matching should not publish query schema implementation helpers."""

    module = import_module("ingestion.catalog.stac.search")

    assert module.__all__ == ["matches_catalog_query", "search_feature_collection"]
    assert not hasattr(module, "CatalogSearchQuery")
    assert not hasattr(module, "query_payload")
    assert not hasattr(module, "DatasetRecord")
    assert not hasattr(module, "STAC_VERSION")
    assert not hasattr(module, "dataset_to_stac_item")
    assert not hasattr(module, "infer_scale")
