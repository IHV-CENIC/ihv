"""Tests for the live PostGIS/pgSTAC catalog store and its direct SQL owners."""

from __future__ import annotations

import json
from importlib import import_module
from importlib.util import find_spec
from pathlib import Path
from typing import Any

from map.ingestion.dataset_contracts import validate_dataset_record
from map.ingestion.live_catalog import LiveCatalogStore
from map.ingestion.pipeline import load_metadata
from map.ingestion.stac_serialization import dataset_to_stac_item


FIXTURES = Path("map/fixtures/datasets")


class FakeCursor:
    """Record catalog SQL and return queued rows for store-level tests."""

    def __init__(self, connection: "FakeConnection") -> None:
        """Bind the cursor to its in-memory connection double."""

        self.connection = connection

    def __enter__(self) -> "FakeCursor":
        """Return this cursor for connection-managed SQL blocks."""

        return self

    def __exit__(self, *exc_info: object) -> None:
        """Leave exception handling to the caller."""

        return None

    def execute(self, query: str, params: Any = None) -> None:
        """Record one SQL statement and its optional parameters."""

        self.connection.executed.append((query, params))

    def fetchone(self) -> Any:
        """Return the next queued single-row result, if present."""

        if self.connection.fetchone_results:
            return self.connection.fetchone_results.pop(0)
        return None

    def fetchall(self) -> list[Any]:
        """Return the next queued multi-row result, if present."""

        if self.connection.fetchall_results:
            return self.connection.fetchall_results.pop(0)
        return []


class FakeConnection:
    """Provide the transaction and cursor surface used by ``LiveCatalogStore``."""

    def __init__(self) -> None:
        """Initialize recorded SQL, queued rows, and connection state."""

        self.executed: list[tuple[str, Any]] = []
        self.fetchone_results: list[Any] = []
        self.fetchall_results: list[list[Any]] = []
        self.closed = False

    def __enter__(self) -> "FakeConnection":
        """Return this connection for transaction-managed SQL blocks."""

        return self

    def __exit__(self, *exc_info: object) -> None:
        """Leave exception handling to the caller."""

        return None

    def cursor(self) -> FakeCursor:
        """Return a cursor that records operations on this connection."""

        return FakeCursor(self)

    def close(self) -> None:
        """Mark the connection closed."""

        self.closed = True


def _queries(connection: FakeConnection) -> str:
    """Return all recorded SQL as one searchable string."""

    return "\n".join(query for query, _params in connection.executed)


def _has_audit_action(connection: FakeConnection, action: str) -> bool:
    """Return whether recorded SQL parameters contain an audit action."""

    return any(
        isinstance(params, tuple) and len(params) > 2 and params[2] == action
        for _query, params in connection.executed
    )


def test_live_catalog_exposes_only_the_store_owner() -> None:
    """Keep SQL, schema, dataset, and pgSTAC helpers private to their owner modules."""

    module = import_module("map.ingestion.live_catalog")

    assert module.__all__ == ["LiveCatalogStore"]
    for name in (
        "DatasetRecord",
        "validate_dataset_record",
        "save_live_dataset",
        "load_live_assets",
        "load_live_products",
        "save_live_asset",
        "save_live_product",
        "initialize_live_catalog_schema",
        "json_adapter",
        "load_related",
        "previous_record",
        "upsert_boundary",
        "upsert_sensor",
        "write_audit",
        "upsert_stac_collections",
        "upsert_stac_item",
    ):
        assert not hasattr(module, name)


def test_live_catalog_related_record_writer_exposes_only_its_operations() -> None:
    """Keep related-record SQL and audit helpers private to their direct owner."""

    module = import_module("map.ingestion.live_catalog_related_records")

    assert module.__all__ == [
        "LiveRelatedRecordCatalog",
        "load_live_assets",
        "load_live_products",
        "save_live_asset",
        "save_live_product",
    ]
    for name in ("load_related", "previous_record", "write_audit", "json_adapter"):
        assert not hasattr(module, name)


def test_live_catalog_dataset_owners_have_direct_surfaces() -> None:
    """Keep dataset reads separate from audited SQL and review mutations."""

    query_module = import_module("map.ingestion.live_catalog_dataset_queries")
    write_module = import_module("map.ingestion.live_catalog_dataset_writes")

    assert find_spec("map.ingestion.live_catalog_datasets") is None
    assert query_module.__all__ == ["LiveDatasetQuery"]
    assert write_module.__all__ == ["LiveDatasetWriter"]
    for name in (
        "DatasetRecord",
        "previous_dataset_geometry",
        "previous_record",
        "write_audit",
        "dataset_geometry_params",
        "dataset_params",
        "geojson_text",
        "json_adapter",
        "review_reasons",
        "save_live_dataset",
    ):
        assert not hasattr(write_module, name)
    assert not hasattr(query_module, "save_live_dataset")


def test_live_catalog_stac_writer_exposes_only_its_operations() -> None:
    """Keep shared audit and JSON helpers private to their defining modules."""

    module = import_module("map.ingestion.live_catalog_stac")

    assert module.__all__ == [
        "LiveStacCatalog",
        "pgstac_collection",
        "pgstac_item",
        "upsert_stac_collections",
        "upsert_stac_item",
    ]
    assert not hasattr(module, "write_audit")
    assert not hasattr(module, "json_adapter")


def test_live_catalog_initialize_creates_spatial_audit_and_review_tables() -> None:
    """Initialization creates every PostGIS catalog, audit, and review table."""

    connection = FakeConnection()
    store = LiveCatalogStore(connection)

    store.initialize()

    queries = _queries(connection)
    assert "create extension if not exists postgis" in queries
    assert "create table if not exists gis.map_catalog_datasets" in queries
    assert "create table if not exists gis.map_catalog_audit" in queries
    assert "create table if not exists gis.map_catalog_review_queue" in queries
    assert "create table if not exists gis.map_catalog_boundaries" in queries
    assert "create table if not exists gis.map_catalog_sensors" in queries
    assert "add column if not exists altitude_asl_m double precision" in queries
    assert "gps_altitude_m" not in queries
    assert "create table if not exists gis.map_catalog_gis_archives" in queries
    assert "create table if not exists gis.map_catalog_gis_features" in queries
    assert "geom geometry(GeometryZ, 4326)" in queries
    assert "create table if not exists gis.map_catalog_gis_resources" in queries
    assert "create table if not exists gis.map_catalog_capture_paths" in queries
    assert "geom geometry(LineString, 4326) not null" in queries
    assert "create table if not exists gis.map_catalog_dataset_footprints" in queries
    assert "using gist (geom)" in queries


def test_live_catalog_save_boundary_upserts_geometry_and_audit_row() -> None:
    """Boundary writes preserve geometry SQL and their audit action."""

    connection = FakeConnection()
    boundary = {
        "boundary_id": "vineyard_block:h4",
        "boundary_name": "H4",
        "boundary_type": "vineyard_block",
        "source_uri": "GIS/IHV-2026-06-24.kmz",
        "bbox": [-122.0, 38.0, -121.0, 39.0],
        "geometry": {
            "type": "MultiPolygon",
            "coordinates": [[[[-122.0, 38.0], [-121.0, 38.0], [-122.0, 38.0]]]],
        },
    }

    path = LiveCatalogStore(connection).save_boundary(boundary)

    queries = _queries(connection)
    assert path.endswith("/vineyard_block:h4")
    assert "insert into gis.map_catalog_boundaries" in queries
    assert "on conflict (boundary_id) do update set" in queries
    assert "ST_SetSRID(ST_GeomFromGeoJSON" in queries
    assert _has_audit_action(connection, "boundary_loaded")


def test_live_catalog_audit_component_writes_source_attributed_events() -> None:
    """The connection-bound audit owner delegates to the canonical audit insert."""

    connection = FakeConnection()

    LiveCatalogStore(connection).audit.write_event(
        "dataset_reviewed",
        "dataset-1",
        {"status": "approved"},
        previous_state={"status": "pending"},
    )

    queries = _queries(connection)
    assert "insert into gis.map_catalog_audit" in queries
    assert _has_audit_action(connection, "dataset_reviewed")


def test_live_catalog_reconciles_only_superseded_same_name_boundary_rows() -> None:
    """Typed loads remove and audit the former all-vineyard-block route record."""

    connection = FakeConnection()
    connection.fetchall_results.append(
        [
            (
                "vineyard_block:big-1-still-boundary",
                "Big 1/Still boundary",
                "vineyard_block",
                {"boundary_id": "vineyard_block:big-1-still-boundary"},
            ),
            (
                "vineyard_block:ca",
                "Ca",
                "vineyard_block",
                {"boundary_id": "vineyard_block:ca"},
            ),
        ]
    )
    records = [
        {
            "boundary_id": "ugcs_route_boundary:big-1-still-boundary",
            "boundary_name": "Big 1/Still boundary",
            "boundary_type": "ugcs_route_boundary",
        },
        {
            "boundary_id": "vineyard_block:ca",
            "boundary_name": "Ca",
            "boundary_type": "vineyard_block",
        },
    ]

    removed = LiveCatalogStore(connection).reconcile_boundary_taxonomy(records)

    assert removed == ["vineyard_block:big-1-still-boundary"]
    queries = _queries(connection)
    assert "boundary_name = any(%s)" in queries
    assert "delete from gis.map_catalog_boundaries" in queries
    assert _has_audit_action(connection, "misclassified_boundary_removed")


def test_live_catalog_save_sensor_upserts_point_and_audit_row() -> None:
    """Sensor writes preserve point geometry SQL and their audit action."""

    connection = FakeConnection()
    sensor = {
        "sensor_id": "sensor:a84041",
        "sensor_name": "SE01-LS",
        "block_id": "Ca",
        "dev_eui": "a84041",
        "source_uri": "GIS/IHV Sensors.csv",
        "coordinate_source": "postgis",
        "altitude_asl_m": 56.0,
        "altitude_vertical_datum": "NAVD88",
        "geometry": {"type": "Point", "coordinates": [-122.1, 38.1]},
    }

    path = LiveCatalogStore(connection).save_sensor(sensor)

    queries = _queries(connection)
    assert path.endswith("/sensor:a84041")
    assert "insert into gis.map_catalog_sensors" in queries
    assert "on conflict (sensor_id) do update set" in queries
    assert "altitude_asl_m" in queries
    assert "gps_altitude_m" not in queries
    assert "ST_SetSRID(ST_GeomFromGeoJSON" in queries
    assert _has_audit_action(connection, "sensor_loaded")


def test_live_catalog_save_dataset_upserts_record_and_audit_row() -> None:
    """Dataset writes upsert their record, geometry, and registration audit."""

    connection = FakeConnection()
    record = validate_dataset_record(load_metadata(FIXTURES / "i360_h4_20260107.json"))

    path = LiveCatalogStore(connection).dataset_writes.save(record)

    queries = _queries(connection)
    assert path.endswith("/i360-20260107-h4-vid-022")
    assert "insert into gis.map_catalog_datasets" in queries
    assert "on conflict (dataset_id) do update set" in queries
    assert "ST_SetSRID(ST_GeomFromGeoJSON" in queries
    assert "insert into gis.map_catalog_audit" in queries
    assert _has_audit_action(connection, "dataset_registered")


def test_live_catalog_review_needed_dataset_writes_review_queue() -> None:
    """A review-needed dataset creates both catalog and review audit records."""

    connection = FakeConnection()
    record = validate_dataset_record(
        load_metadata(FIXTURES / "needs_review_unknown_block.json")
    )

    LiveCatalogStore(connection).dataset_writes.save(record)

    queries = _queries(connection)
    assert "insert into gis.map_catalog_review_queue" in queries
    assert _has_audit_action(connection, "review_queued")


def test_live_catalog_save_stac_item_uses_pgstac_upsert_and_audit() -> None:
    """STAC writes use pgSTAC operations and retain their catalog audit."""

    connection = FakeConnection()
    record = validate_dataset_record(load_metadata(FIXTURES / "i360_h4_20260107.json"))
    item = dataset_to_stac_item(record)

    path = LiveCatalogStore(connection).stac.save_item(item)

    queries = _queries(connection)
    assert path == "pgstac.items/ihv-i360-row-video/i360-20260107-h4-vid-022"
    assert "select pgstac.get_item" in queries
    assert "select pgstac.upsert_item" in queries
    assert _has_audit_action(connection, "stac_item_saved")


def test_live_catalog_stac_component_creates_and_updates_collections() -> None:
    """Collection writes select the matching pgSTAC operation and retain stable locations."""

    connection = FakeConnection()
    connection.fetchone_results.extend(
        [None, ({"id": "existing-collection", "type": "Collection"},)]
    )
    collections = [
        {"id": "new-collection", "type": "Collection"},
        {"id": "existing-collection", "type": "Collection"},
    ]

    paths = LiveCatalogStore(connection).stac.save_collections(collections)

    queries = _queries(connection)
    assert paths == [
        "pgstac.collections/new-collection",
        "pgstac.collections/existing-collection",
    ]
    assert "select pgstac.create_collection" in queries
    assert "select pgstac.update_collection" in queries
    assert (
        sum(
            1
            for _query, params in connection.executed
            if isinstance(params, tuple)
            and len(params) > 2
            and params[2] == "stac_collection_saved"
        )
        == 2
    )


def test_live_catalog_persists_and_reads_related_asset_and_product_records() -> None:
    """Related records retain their SQL tables, URIs, and audit actions through the store."""

    connection = FakeConnection()
    store = LiveCatalogStore(connection)
    dataset_id = "i360-20260107-h4-vid-022"
    asset = {
        "asset_id": "preview",
        "role": "thumbnail",
        "asset_uri": "s3://ihv-cenic/previews/i360.jpg",
    }
    product = {
        "product_name": "orthomosaic",
        "asset_uri": "s3://ihv-cenic/products/i360.tif",
    }

    asset_uri = store.related_records.save_asset(dataset_id, asset)
    product_uri = store.related_records.save_product(dataset_id, product)
    connection.fetchall_results.extend([[(asset,)], [(product,)]])

    assert asset_uri.endswith(f"/{dataset_id}/preview")
    assert product_uri.endswith(f"/{dataset_id}/orthomosaic")
    assert store.related_records.load_assets(dataset_id) == [asset]
    assert store.related_records.load_products(dataset_id) == [product]
    queries = _queries(connection)
    assert "insert into gis.map_catalog_assets" in queries
    assert "insert into gis.map_catalog_products" in queries
    assert _has_audit_action(connection, "asset_attached")
    assert _has_audit_action(connection, "asset_processed")


def test_live_catalog_load_and_list_datasets_validate_records() -> None:
    """Dataset reads validate both single and stable ordered result rows."""

    payload = load_metadata(FIXTURES / "i360_h4_20260107.json")
    connection = FakeConnection()
    connection.fetchone_results.append((payload,))
    connection.fetchall_results.append([(payload,)])
    store = LiveCatalogStore(connection)

    loaded = store.dataset_queries.load("i360-20260107-h4-vid-022")
    listed = store.dataset_queries.list()

    assert loaded.dataset_id == "i360-20260107-h4-vid-022"
    assert [record.dataset_id for record in listed] == ["i360-20260107-h4-vid-022"]


def test_live_catalog_geojson_params_keep_spatial_geometries() -> None:
    """Dataset persistence retains point, capture-path, and footprint geometries."""

    payload = load_metadata(FIXTURES / "i360_h4_20260107.json")
    payload["geometry"] = {
        "type": "Point",
        "coordinates": [-122.9, 38.45],
    }
    payload["capture_path"] = {
        "type": "LineString",
        "coordinates": [[-122.906, 38.45], [-122.899, 38.456]],
    }
    payload["footprint"] = {
        "type": "Polygon",
        "coordinates": [
            [
                [-122.906, 38.45],
                [-122.899, 38.45],
                [-122.899, 38.456],
                [-122.906, 38.456],
                [-122.906, 38.45],
            ]
        ],
    }
    record = validate_dataset_record(payload)
    connection = FakeConnection()

    LiveCatalogStore(connection).dataset_writes.save(record)

    queries = _queries(connection)
    dataset_params = next(
        params
        for query, params in connection.executed
        if "insert into gis.map_catalog_datasets" in query
    )
    assert json.loads(dataset_params["geometry"]) == payload["geometry"]
    assert json.loads(dataset_params["capture_path"]) == payload["capture_path"]
    assert json.loads(dataset_params["footprint"]) == payload["footprint"]
    assert "insert into gis.map_catalog_capture_paths" in queries
    assert "insert into gis.map_catalog_dataset_footprints" in queries
    assert _has_audit_action(connection, "capture_path_saved")
    assert _has_audit_action(connection, "dataset_footprint_saved")
