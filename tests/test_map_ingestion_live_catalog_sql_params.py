"""Tests for pure live-catalog SQL parameter helpers."""

from __future__ import annotations

import sys
from importlib import import_module
from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace

import pytest

from map.ingestion.live_catalog_record_queries import previous_record
from map.ingestion.live_catalog_sql_params import geojson_text, json_adapter


def test_geojson_text_is_deterministic_and_rejects_non_mappings() -> None:
    """GeoJSON mappings should serialize for PostGIS while other values stay absent."""

    assert geojson_text({"coordinates": [1, 2], "type": "Point"}) == (
        '{"coordinates": [1, 2], "type": "Point"}'
    )
    assert geojson_text(None) is None
    assert geojson_text("not-geojson") is None


def test_live_catalog_json_adapter_requires_the_packaged_psycopg_driver(
    monkeypatch,
) -> None:
    """Keep live-catalog JSON writes from silently falling back to raw mappings."""

    source = Path("map/ingestion/live_catalog_sql_params.py").read_text(encoding="utf-8")

    class Json:
        def __init__(self, value: object) -> None:
            self.value = value

    monkeypatch.setitem(sys.modules, "psycopg2.extras", SimpleNamespace(Json=Json))

    adapted = json_adapter({"catalog": "record"})

    assert isinstance(adapted, Json)
    assert adapted.value == {"catalog": "record"}
    assert "except ImportError" not in source


def test_live_catalog_sql_owners_are_direct_and_aggregate_is_retired() -> None:
    """Keep audit, record-query, and spatial operations in direct modules."""

    audit = import_module("map.ingestion.live_catalog_audit")
    queries = import_module("map.ingestion.live_catalog_record_queries")
    spatial = import_module("map.ingestion.live_catalog_spatial")

    assert find_spec("map.ingestion.live_catalog_sql") is None
    assert audit.__all__ == ["LiveCatalogAudit", "write_audit"]
    assert queries.__all__ == ["load_related_records", "previous_record"]
    assert spatial.__all__ == [
        "reconcile_boundary_taxonomy",
        "upsert_boundary",
        "upsert_sensor",
    ]
    assert not hasattr(audit, "previous_record")
    assert not hasattr(queries, "write_audit")
    assert not hasattr(spatial, "LiveCatalogAudit")


def test_previous_record_rejects_mismatched_key_columns() -> None:
    """Fail before SQL execution when a caller supplies an incomplete key."""

    with pytest.raises(ValueError, match=r"expected 2 key\(s\), got 1"):
        previous_record(
            object(),
            "gis",
            "map_catalog_assets",
            ("dataset_id", "asset_id"),
            ("dataset-1",),
        )


def test_live_catalog_sql_params_does_not_reexport_dataset_contract() -> None:
    """Keep the dataset record contract owned by the dataset_contracts module."""

    module = import_module("map.ingestion.live_catalog_sql_params")

    assert module.__all__ == [
        "boundary_params",
        "dataset_geometry_params",
        "dataset_params",
        "geojson_text",
        "json_adapter",
        "sensor_params",
    ]
    assert not hasattr(module, "DatasetRecord")
