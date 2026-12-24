"""Live PostGIS/pgSTAC catalog persistence and SQL integration regressions."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ingestion.catalog.dataset_contracts import validate_dataset_record
from ingestion.catalog.live.catalog import LiveCatalogStore
from ingestion.workflows.pipeline import load_metadata
from ingestion.catalog.stac.items import dataset_to_stac_item

from tests.support.postgres_test_support import RecordingConnection


FIXTURES = Path("map/fixtures/datasets")


def _queries(connection: RecordingConnection) -> str:
    """Return all recorded SQL as one searchable string."""

    return "\n".join(query for query, _params in connection.executed)


def _has_audit_action(connection: RecordingConnection, action: str) -> bool:
    """Return whether recorded SQL parameters contain an audit action."""

    return any(
        isinstance(params, tuple) and len(params) > 2 and params[2] == action
        for _query, params in connection.executed
    )


def test_live_catalog_initialize_creates_spatial_audit_and_review_tables() -> None:
    """Initialization creates every PostGIS catalog, audit, and review table."""

    connection = RecordingConnection()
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

    connection = RecordingConnection()
    boundary = {
        "boundary_id": "vineyard_block:h4",
        "boundary_name": "H4",
        "boundary_type": "vineyard_block",
        "source_uri": "gis/maps/IHV-2026-06-24.kmz",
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

    connection = RecordingConnection()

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

    connection = RecordingConnection()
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
    connection.assert_drained()


def test_live_catalog_save_sensor_upserts_point_and_audit_row() -> None:
    """Sensor writes preserve point geometry SQL and their audit action."""

    connection = RecordingConnection()
    sensor = {
        "sensor_id": "sensor:a84041",
        "sensor_name": "SE01-LS",
        "block_id": "Ca",
        "dev_eui": "a84041",
        "source_uri": "gis/data/IHV Sensors.csv",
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

    connection = RecordingConnection()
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

    connection = RecordingConnection()
    record = validate_dataset_record(
        load_metadata(FIXTURES / "needs_review_unknown_block.json")
    )

    LiveCatalogStore(connection).dataset_writes.save(record)

    queries = _queries(connection)
    assert "insert into gis.map_catalog_review_queue" in queries
    assert _has_audit_action(connection, "review_queued")


def test_live_catalog_save_stac_item_uses_pgstac_upsert_and_audit() -> None:
    """STAC writes use pgSTAC operations and retain their catalog audit."""

    connection = RecordingConnection()
    record = validate_dataset_record(load_metadata(FIXTURES / "i360_h4_20260107.json"))
    item = dataset_to_stac_item(record)

    path = LiveCatalogStore(connection).stac.save_item(item)

    queries = _queries(connection)
    assert path == "pgstac.items/ihv-i360-row-video/i360-20260107-h4-vid-022"
    assert "select pgstac.get_item" in queries
    assert "select pgstac.upsert_item" in queries
    assert _has_audit_action(connection, "stac_item_saved")


def test_live_catalog_removes_an_archived_stac_item_and_audits_its_previous_state() -> None:
    """An unlisted dataset loses its pgSTAC item, and the audit row keeps the item."""

    item = {"id": "derived-old", "collection": "ihv-derived-rasters"}
    archived = {"id": "derived-old", "collection": "ihv-derived-rasters-superseded"}
    connection = RecordingConnection(fetchone_results=[(item,), (archived,)])

    removed = LiveCatalogStore(connection).stac.remove_item(
        "derived-old", "ihv-derived-rasters"
    )

    queries = _queries(connection)
    assert removed is True
    assert queries.index("set local search_path to pgstac, public") < queries.index(
        "select pgstac.delete_item"
    )
    assert connection.executed[2][1] == ("derived-old", "ihv-derived-rasters-superseded")
    assert _has_audit_action(connection, "stac_item_deleted")
    audit = next(p for _q, p in connection.executed if isinstance(p, tuple) and len(p) > 2)
    assert '"id": "derived-old"' in str(audit[4])
    connection.assert_drained()
    absent = RecordingConnection()
    assert LiveCatalogStore(absent).stac.remove_item("missing", "ihv-derived-rasters") is False
    assert "select pgstac.delete_item" not in _queries(absent)


def test_live_catalog_keeps_an_item_that_has_no_archive_copy() -> None:
    """The delete waits for an archive copy, so a missing copy rolls the removal back."""

    item = {"id": "derived-old", "collection": "ihv-derived-rasters"}
    connection = RecordingConnection(fetchone_results=[(item,), None])

    with pytest.raises(RuntimeError, match="archive the STAC item before its removal"):
        LiveCatalogStore(connection).stac.remove_item("derived-old", "ihv-derived-rasters")

    assert "select pgstac.delete_item" not in _queries(connection)
    assert not _has_audit_action(connection, "stac_item_deleted")


def _archive_run(readback: dict[str, object]) -> RecordingConnection:
    """Archive one item into a new archive collection, with the given read-back copy."""

    item = {
        "id": "derived-old",
        "collection": "ihv-derived-rasters",
        "properties": {"datetime": "2025-12-16T13:33:00Z"},
        "assets": {"orthophoto": {"href": "https://example/old.tif"}},
    }
    source = {
        "id": "ihv-derived-rasters",
        "type": "Collection",
        "title": "IHV Derived Rasters",
    }
    return RecordingConnection(fetchone_results=[(item,), None, (source,), None, (readback,)])


ARCHIVE_PROPERTIES = {"superseded_by": "derived-new", "superseded_at": "2026-12-24T01:00:00Z"}


def test_live_catalog_archives_an_item_and_reads_the_copy_back_after_the_commit() -> None:
    """The copy goes to a new archive collection with the live fields, then reads back."""

    readback = {
        "id": "derived-old",
        "collection": "ihv-derived-rasters-superseded",
        "properties": {"datetime": "2025-12-16T13:33:00+00:00", **ARCHIVE_PROPERTIES},
        "assets": {"orthophoto": {"href": "https://example/old.tif"}},
    }
    connection = _archive_run(readback)

    archived = LiveCatalogStore(connection).stac.archive_item(
        "derived-old", "ihv-derived-rasters", ARCHIVE_PROPERTIES
    )

    assert archived is True
    statements = [query.split("(")[0] for query, _params in connection.executed]
    upsert = statements.index("select pgstac.upsert_item")
    assert statements.index("select pgstac.create_collection") < upsert
    assert statements[-1] == "select pgstac.get_item" and len(statements) - 1 > upsert
    assert "select pgstac.delete_item" not in _queries(connection)
    collection = connection.executed[3][1][0].adapted
    assert (collection["id"], collection["links"]) == ("ihv-derived-rasters-superseded", [])
    assert collection["title"] == "IHV Derived Rasters (superseded)"
    assert _has_audit_action(connection, "stac_item_archived")
    assert connection.transaction_exits == 2
    connection.assert_drained()


def test_live_catalog_archive_fails_when_the_copy_reads_back_changed() -> None:
    """A copy without its archive properties fails the archive step."""

    readback = {"id": "derived-old", "collection": "ihv-derived-rasters-superseded"}
    connection = _archive_run(readback)

    with pytest.raises(RuntimeError, match="reads back changed"):
        LiveCatalogStore(connection).stac.archive_item(
            "derived-old", "ihv-derived-rasters", ARCHIVE_PROPERTIES
        )
    assert "select pgstac.delete_item" not in _queries(connection)


def test_live_catalog_stac_component_creates_and_updates_collections() -> None:
    """Collection writes select the matching pgSTAC operation and retain stable locations."""

    connection = RecordingConnection()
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
    connection.assert_drained()


def test_live_catalog_persists_and_reads_related_asset_and_product_records() -> None:
    """Related records retain their SQL tables, URIs, and audit actions through the store."""

    connection = RecordingConnection()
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

    asset_uri = store.related_record_writes.save(dataset_id, asset, kind="asset")
    product_uri = store.related_record_writes.save(dataset_id, product, kind="product")
    connection.fetchall_results.extend([[(asset,)], [(product,)]])

    assert asset_uri.endswith(f"/{dataset_id}/preview")
    assert product_uri.endswith(f"/{dataset_id}/orthomosaic")
    assert store.related_record_queries.load(dataset_id, kind="asset") == [asset]
    assert store.related_record_queries.load(dataset_id, kind="product") == [product]
    queries = _queries(connection)
    assert "insert into gis.map_catalog_assets" in queries
    assert "insert into gis.map_catalog_products" in queries
    assert (
        "select record from gis.map_catalog_assets where dataset_id = %s and asset_id = %s"
    ) in queries
    assert (
        "select record from gis.map_catalog_products "
        "where dataset_id = %s and product_name = %s"
    ) in queries
    asset_params = next(
        params
        for query, params in connection.executed
        if "insert into gis.map_catalog_assets" in query
    )
    product_params = next(
        params
        for query, params in connection.executed
        if "insert into gis.map_catalog_products" in query
    )
    assert asset_params[:4] == (
        dataset_id,
        "preview",
        "thumbnail",
        "s3://ihv-cenic/previews/i360.jpg",
    )
    assert asset_params[4].adapted == asset
    assert product_params[:3] == (
        dataset_id,
        "orthomosaic",
        "s3://ihv-cenic/products/i360.tif",
    )
    assert product_params[3].adapted == product
    assert _has_audit_action(connection, "asset_attached")
    assert _has_audit_action(connection, "asset_processed")
    connection.assert_drained()


def test_live_catalog_load_and_list_datasets_validate_records() -> None:
    """Dataset reads validate both single and stable ordered result rows."""

    payload = load_metadata(FIXTURES / "i360_h4_20260107.json")
    connection = RecordingConnection()
    connection.fetchone_results.append((payload,))
    connection.fetchall_results.append([(payload,)])
    store = LiveCatalogStore(connection)

    loaded = store.dataset_queries.load("i360-20260107-h4-vid-022")
    listed = store.dataset_queries.list()

    assert loaded.dataset_id == "i360-20260107-h4-vid-022"
    assert [record.dataset_id for record in listed] == ["i360-20260107-h4-vid-022"]
    connection.assert_drained()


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
    connection = RecordingConnection()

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
