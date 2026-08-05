"""Tests for pure live-catalog SQL parameter helpers."""

from __future__ import annotations

import sys
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace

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


def test_live_catalog_sql_does_not_reexport_parameter_helpers() -> None:
    """Connection-backed SQL operations should expose only their own public helpers."""

    module = import_module("map.ingestion.live_catalog_sql")

    assert module.__all__ == [
        "LiveCatalogAudit",
        "load_related",
        "previous_dataset_geometry",
        "previous_record",
        "reconcile_boundary_taxonomy",
        "upsert_boundary",
        "upsert_sensor",
        "write_audit",
    ]
    assert not hasattr(module, "dataset_params")
    assert not hasattr(module, "geojson_text")
    assert not hasattr(module, "json_adapter")
    assert not hasattr(module, "change_source")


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
