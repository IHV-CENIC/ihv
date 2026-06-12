"""Tests for the live PostGIS/pgSTAC catalog adapter."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from map.ingestion.contracts import validate_dataset_record
from map.ingestion.live_catalog import LiveCatalogStore
from map.ingestion.pipeline import load_metadata
from map.ingestion.stac_serialization import dataset_to_stac_item


FIXTURES = Path("map/fixtures/datasets")


class FakeCursor:
    def __init__(self, connection: "FakeConnection") -> None:
        self.connection = connection

    def __enter__(self) -> "FakeCursor":
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None

    def execute(self, query: str, params: Any = None) -> None:
        self.connection.executed.append((query, params))

    def fetchone(self) -> Any:
        if self.connection.fetchone_results:
            return self.connection.fetchone_results.pop(0)
        return None

    def fetchall(self) -> list[Any]:
        if self.connection.fetchall_results:
            return self.connection.fetchall_results.pop(0)
        return []


class FakeConnection:
    def __init__(self) -> None:
        self.executed: list[tuple[str, Any]] = []
        self.fetchone_results: list[Any] = []
        self.fetchall_results: list[list[Any]] = []
        self.closed = False

    def __enter__(self) -> "FakeConnection":
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None

    def cursor(self) -> FakeCursor:
        return FakeCursor(self)

    def close(self) -> None:
        self.closed = True


def _queries(connection: FakeConnection) -> str:
    return "\n".join(query for query, _params in connection.executed)


def _has_audit_action(connection: FakeConnection, action: str) -> bool:
    return any(
        isinstance(params, tuple) and len(params) > 2 and params[2] == action
        for _query, params in connection.executed
    )


def test_live_catalog_initialize_creates_spatial_audit_and_review_tables() -> None:
    connection = FakeConnection()
    store = LiveCatalogStore(connection)

    store.initialize()

    queries = _queries(connection)
    assert "create extension if not exists postgis" in queries
    assert "create table if not exists gis.map_catalog_datasets" in queries
    assert "create table if not exists gis.map_catalog_audit" in queries
    assert "create table if not exists gis.map_catalog_review_queue" in queries
    assert "using gist (geom)" in queries


def test_live_catalog_save_dataset_upserts_record_and_audit_row() -> None:
    connection = FakeConnection()
    record = validate_dataset_record(load_metadata(FIXTURES / "i360_h4_20260107.json"))

    path = LiveCatalogStore(connection).save_dataset(record)

    queries = _queries(connection)
    assert path.endswith("/i360-20260107-h4-vid-022")
    assert "insert into gis.map_catalog_datasets" in queries
    assert "on conflict (dataset_id) do update set" in queries
    assert "ST_SetSRID(ST_GeomFromGeoJSON" in queries
    assert "insert into gis.map_catalog_audit" in queries
    assert _has_audit_action(connection, "dataset_registered")


def test_live_catalog_review_needed_dataset_writes_review_queue() -> None:
    connection = FakeConnection()
    record = validate_dataset_record(
        load_metadata(FIXTURES / "needs_review_unknown_block.json")
    )

    LiveCatalogStore(connection).save_dataset(record)

    queries = _queries(connection)
    assert "insert into gis.map_catalog_review_queue" in queries
    assert _has_audit_action(connection, "review_queued")


def test_live_catalog_save_stac_item_uses_pgstac_upsert_and_audit() -> None:
    connection = FakeConnection()
    record = validate_dataset_record(load_metadata(FIXTURES / "i360_h4_20260107.json"))
    item = dataset_to_stac_item(record)

    path = LiveCatalogStore(connection).save_stac_item(item)

    queries = _queries(connection)
    assert path == "pgstac.items/ihv-i360-row-video/i360-20260107-h4-vid-022"
    assert "select pgstac.get_item" in queries
    assert "select pgstac.upsert_item" in queries
    assert _has_audit_action(connection, "stac_item_saved")


def test_live_catalog_load_and_list_datasets_validate_records() -> None:
    payload = load_metadata(FIXTURES / "i360_h4_20260107.json")
    connection = FakeConnection()
    connection.fetchone_results.append((payload,))
    connection.fetchall_results.append([(payload,)])
    store = LiveCatalogStore(connection)

    loaded = store.load_dataset("i360-20260107-h4-vid-022")
    listed = store.list_datasets()

    assert loaded.dataset_id == "i360-20260107-h4-vid-022"
    assert [record.dataset_id for record in listed] == ["i360-20260107-h4-vid-022"]


def test_live_catalog_geojson_params_keep_spatial_geometries() -> None:
    payload = load_metadata(FIXTURES / "i360_h4_20260107.json")
    payload["geometry"] = {
        "type": "Point",
        "coordinates": [-122.9, 38.45],
    }
    record = validate_dataset_record(payload)
    connection = FakeConnection()

    LiveCatalogStore(connection).save_dataset(record)

    dataset_params = next(
        params
        for query, params in connection.executed
        if "insert into gis.map_catalog_datasets" in query
    )
    assert json.loads(dataset_params["geometry"]) == payload["geometry"]
