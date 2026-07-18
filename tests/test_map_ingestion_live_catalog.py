"""Tests for the live PostGIS/pgSTAC catalog adapter."""

from __future__ import annotations

import json
from importlib import import_module
from pathlib import Path
from typing import Any

import pytest

from map.ingestion.boundaries import boundary_records_from_source
from map.ingestion.cli_parser import build_parser
from map.ingestion.dataset_contracts import validate_dataset_record
from map.ingestion.live_catalog import LiveCatalogStore
from map.ingestion.pipeline import load_metadata
from map.ingestion.sensors import sensor_records_from_csv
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
        "load_live_assets",
        "load_live_products",
        "save_live_asset",
        "save_live_product",
    ]
    for name in ("load_related", "previous_record", "write_audit", "json_adapter"):
        assert not hasattr(module, name)


def test_live_catalog_dataset_writer_exposes_only_its_owner() -> None:
    """Keep dataset SQL and review dependencies private to their defining modules."""

    module = import_module("map.ingestion.live_catalog_datasets")

    assert module.__all__ == ["save_live_dataset"]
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
    ):
        assert not hasattr(module, name)


def test_live_catalog_stac_writer_exposes_only_its_operations() -> None:
    """Keep shared audit and JSON helpers private to their defining modules."""

    module = import_module("map.ingestion.live_catalog_stac")

    assert module.__all__ == [
        "pgstac_collection",
        "pgstac_item",
        "upsert_stac_collections",
        "upsert_stac_item",
    ]
    assert not hasattr(module, "write_audit")
    assert not hasattr(module, "json_adapter")


def test_live_catalog_initialize_creates_spatial_audit_and_review_tables() -> None:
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
    assert "create table if not exists gis.map_catalog_capture_paths" in queries
    assert "geom geometry(LineString, 4326) not null" in queries
    assert "create table if not exists gis.map_catalog_dataset_footprints" in queries
    assert "using gist (geom)" in queries


def test_boundary_records_from_kml_source_close_rings(tmp_path: Path) -> None:
    kml = tmp_path / "blocks.kml"
    kml.write_text(
        """
        <kml><Document><Placemark><name>Block A</name><Polygon><outerBoundaryIs>
        <LinearRing><coordinates>-122,38,0 -121,38,0 -121,39,0</coordinates></LinearRing>
        </outerBoundaryIs></Polygon></Placemark></Document></kml>
        """,
        encoding="utf-8",
    )

    records = boundary_records_from_source(kml)

    assert len(records) == 1
    record = records[0]
    assert record["boundary_id"] == "vineyard_block:block-a"
    assert record["bbox"] == [-122.0, 38.0, -121.0, 39.0]
    ring = record["geometry"]["coordinates"][0][0]
    assert ring[0] == ring[-1]


def test_live_catalog_save_boundary_upserts_geometry_and_audit_row() -> None:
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


def test_sensor_records_from_csv_prefer_thingsboard_coordinates(tmp_path: Path) -> None:
    csv_path = tmp_path / "sensors.csv"
    influx_path = tmp_path / "influx-devices.csv"
    csv_path.write_text(
        "\n".join(
            [
                (
                    "Device Name,Block,Label,Description,Slope,Fix,IDB Device Name,euid,"
                    "Thingsboard coords,kmz coords"
                ),
                (
                    "SE01-LS,Ca,Soil,Probe,Upper,RTK,SE01-LS,a84041,"
                    '"lat=38.1, lon=-122.1","lat=38.2, lon=-122.2"'
                ),
                (
                    "Soil Matric Sensor,B North,Soil,Probe,Lower,RTK,"
                    "SDI-12-LS-US915-4 ( TEROS 22 ),a84042,"
                    '"lat=38.3, lon=-122.3","lat=38.4, lon=-122.4"'
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    _write_influx_device_csv(influx_path, ["SE01-LS", "SDI-12-LS-US915-4"])

    records = sensor_records_from_csv(csv_path, influx_source=influx_path)

    assert len(records) == 2
    record = records[0]
    assert record["sensor_id"] == "sensor:se01-ls"
    assert record["block_id"] == "Ca"
    assert record["coordinate_source"] == "thingsboard"
    assert record["geometry"] == {"type": "Point", "coordinates": [-122.1, 38.1]}
    assert record["idb_device_name"] == "SE01-LS"
    assert record["influx_bucket"] == "ihv"
    assert record["influx_device_id"] == "SE01-LS"
    assert record["influx_tags"] == {"device_name": "SE01-LS"}
    assert record["influx_tag_source"] == str(influx_path)
    assert record["source_references"] == [str(csv_path), str(influx_path)]

    parenthetical = records[1]
    assert parenthetical["idb_device_name"] == "SDI-12-LS-US915-4 ( TEROS 22 )"
    assert parenthetical["influx_device_id"] == "SDI-12-LS-US915-4"


def test_checked_in_sensor_export_links_the_four_verified_em500_devices() -> None:
    """Keep verified EM500 GIS rows joined to their live Influx device names."""

    expected = {
        "EM500-CO2-915M-5": ("24e124126f426180", "B North"),
        "EM500-CO2-915M-6": ("24e124126f427032", "Ca"),
        "EM500-CO2-915M-7": ("24e124126f427423", "F"),
        "EM500-CO2-915M-8": ("24e124126f427446", "P"),
    }
    all_records = sensor_records_from_csv()
    records = {
        record["sensor_name"]: record
        for record in all_records
        if record["sensor_name"] in expected
    }

    assert len(all_records) == 40
    assert all("influx_device_id" in record for record in all_records)
    assert set(records) == set(expected)
    for device_name, (dev_eui, block_id) in expected.items():
        assert records[device_name]["dev_eui"] == dev_eui
        assert records[device_name]["block_id"] == block_id
        assert records[device_name]["influx_device_id"] == device_name


def test_load_sensors_parser_accepts_influx_device_source() -> None:
    """The sensor loader CLI exposes the Influx device inventory source."""

    args = build_parser().parse_args(
        [
            "load-sensors",
            "--source",
            "GIS/IHV Sensors.csv",
            "--influx-device-source",
            "metadata/influxdb device query.csv",
        ]
    )

    assert args.influx_device_source == "metadata/influxdb device query.csv"


def test_live_catalog_save_sensor_upserts_point_and_audit_row() -> None:
    connection = FakeConnection()
    sensor = {
        "sensor_id": "sensor:a84041",
        "sensor_name": "SE01-LS",
        "block_id": "Ca",
        "dev_eui": "a84041",
        "source_uri": "GIS/IHV Sensors.csv",
        "coordinate_source": "thingsboard",
        "geometry": {"type": "Point", "coordinates": [-122.1, 38.1]},
    }

    path = LiveCatalogStore(connection).save_sensor(sensor)

    queries = _queries(connection)
    assert path.endswith("/sensor:a84041")
    assert "insert into gis.map_catalog_sensors" in queries
    assert "on conflict (sensor_id) do update set" in queries
    assert "ST_SetSRID(ST_GeomFromGeoJSON" in queries
    assert _has_audit_action(connection, "sensor_loaded")


def _write_influx_device_csv(path: Path, device_names: list[str]) -> None:
    """Write the Flux annotated CSV shape used by the checked-in Influx export."""

    lines = [
        "#group,false,false,true,false",
        "#datatype,string,long,string,string",
        "#default,_result,,,",
        ",result,table,device_name,_value",
    ]
    lines.extend(
        f",,{index},{device_name},{device_name}"
        for index, device_name in enumerate(device_names)
    )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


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

    asset_uri = store.save_asset(dataset_id, asset)
    product_uri = store.save_product(dataset_id, product)
    connection.fetchall_results.extend([[(asset,)], [(product,)]])

    assert asset_uri.endswith(f"/{dataset_id}/preview")
    assert product_uri.endswith(f"/{dataset_id}/orthomosaic")
    assert store.load_assets(dataset_id) == [asset]
    assert store.load_products(dataset_id) == [product]
    queries = _queries(connection)
    assert "insert into gis.map_catalog_assets" in queries
    assert "insert into gis.map_catalog_products" in queries
    assert _has_audit_action(connection, "asset_attached")
    assert _has_audit_action(connection, "asset_processed")


def test_stac_item_prefers_explicit_published_http_asset_urls() -> None:
    """Published HTTP(S) links replace internal storage URIs in STAC assets."""

    payload = load_metadata(FIXTURES / "i360_h4_20260107.json")
    payload["public_asset_uri"] = "https://assets.example.test/i360.cog.tif"
    payload["media_type"] = "image/tiff; application=geotiff; profile=cloud-optimized"
    record = validate_dataset_record(payload)
    item = dataset_to_stac_item(
        record,
        attached_assets=[
            {
                "asset_id": "thumbnail",
                "asset_uri": "s3://ihv-cenic/thumb.jpg",
                "public_asset_uri": "https://assets.example.test/thumb.jpg",
                "role": "thumbnail",
            }
        ],
        products=[
            {
                "product_name": "cog",
                "asset_uri": "s3://ihv-cenic/cog.tif",
                "public_asset_uri": "http://assets.example.test/cog.tif",
            }
        ],
    )

    assert item["assets"]["data"]["href"] == "https://assets.example.test/i360.cog.tif"
    assert item["assets"]["data"]["title"] == "Published HTTP asset"
    assert item["assets"]["data"]["type"] == payload["media_type"]
    assert item["assets"]["thumbnail"]["href"] == "https://assets.example.test/thumb.jpg"
    assert item["assets"]["cog"]["href"] == "http://assets.example.test/cog.tif"


def test_published_rgb_cog_fixture_exposes_a_map_loadable_asset() -> None:
    """The published Pix4D orthomosaic is discoverable as an HTTPS COG asset."""

    record = validate_dataset_record(
        load_metadata(FIXTURES / "derived_rgb_20260601_orthomosaic.json")
    )
    item = dataset_to_stac_item(record)

    assert item["collection"] == "ihv-derived-rasters"
    assert item["properties"]["ihv:processing_state"] == "published"
    assert item["assets"]["data"] == {
        "href": (
            "https://s3-west.nrp-nautilus.io/ihv-cenic/IHV/PUBLISHED/COG/GIS/"
            "IHV-2026-06-01/Orthomosaic.rgb.cog.tif"
        ),
        "roles": ["data"],
        "title": "Published HTTP asset",
        "type": "image/tiff; application=geotiff; profile=cloud-optimized",
    }


def test_stac_item_preserves_derived_from_source_dataset_ids() -> None:
    """Derived raster items expose their source dataset linkage in STAC properties."""

    payload = load_metadata(FIXTURES / "i360_h4_20260107.json")
    payload["asset_class"] = "derived_raster"
    payload["derived_from"] = ["drone-multispectral-20260108-h4"]
    record = validate_dataset_record(payload)

    item = dataset_to_stac_item(record)

    assert item["properties"]["ihv:derived_from"] == ["drone-multispectral-20260108-h4"]


def test_stac_item_rejects_non_http_published_asset_urls() -> None:
    """The publication field cannot silently reintroduce unsupported URI schemes."""

    payload = load_metadata(FIXTURES / "i360_h4_20260107.json")
    payload["public_asset_uri"] = "s3://ihv-cenic/not-published.tif"
    record = validate_dataset_record(payload)

    with pytest.raises(ValueError, match="public_asset_uri"):
        dataset_to_stac_item(record)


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

    LiveCatalogStore(connection).save_dataset(record)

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
