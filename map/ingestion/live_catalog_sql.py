"""SQL parameter and lookup helpers for the live map catalog store."""

from __future__ import annotations

import json
from typing import Any, Mapping

from map.ingestion.contracts import DatasetRecord
from map.ingestion.store_support import change_source


def json_adapter(value: Any) -> Any:
    """Return a psycopg JSON adapter without importing psycopg at module import time."""

    try:
        from psycopg2.extras import Json
    except ImportError:
        return value

    return Json(value)


def dataset_params(record: DatasetRecord) -> dict[str, Any]:
    """Return SQL parameters for one dataset upsert."""

    payload = record.to_dict()
    return {
        "dataset_id": record.dataset_id,
        "asset_class": record.asset_class,
        "modality": str(payload["modality"]),
        "block_id": record.block_id,
        "capture_start": str(payload["capture_start"]),
        "capture_end": str(payload["capture_end"]),
        "processing_state": record.processing_state,
        "storage_uri": str(payload["storage_uri"]),
        "bbox": json_adapter(payload.get("bbox")) if payload.get("bbox") else None,
        "record": json_adapter(payload),
        "geometry": geojson_text(payload.get("geometry")),
        "capture_path": geojson_text(payload.get("capture_path")),
        "footprint": geojson_text(payload.get("footprint")),
        "created_at": payload["created_at"],
        "updated_at": payload["updated_at"],
        "processed_date": payload["processed_date"],
    }


def boundary_params(boundary: Mapping[str, Any]) -> dict[str, Any]:
    """Return SQL parameters for one boundary upsert."""

    return {
        "boundary_id": str(boundary["boundary_id"]),
        "boundary_type": str(boundary["boundary_type"]),
        "boundary_name": str(boundary["boundary_name"]),
        "source_uri": str(boundary["source_uri"]),
        "bbox": json_adapter(boundary.get("bbox")) if boundary.get("bbox") else None,
        "record": json_adapter(dict(boundary)),
        "geometry": geojson_text(boundary.get("geometry")),
    }


def sensor_params(sensor: Mapping[str, Any]) -> dict[str, Any]:
    """Return SQL parameters for one sensor upsert."""

    return {
        "sensor_id": str(sensor["sensor_id"]),
        "sensor_name": str(sensor["sensor_name"]),
        "block_id": sensor.get("block_id"),
        "dev_eui": sensor.get("dev_eui"),
        "source_uri": str(sensor["source_uri"]),
        "coordinate_source": str(sensor["coordinate_source"]),
        "record": json_adapter(dict(sensor)),
        "geometry": geojson_text(sensor.get("geometry")),
    }


def dataset_geometry_params(record: Mapping[str, Any], geometry: str) -> dict[str, Any]:
    """Return SQL parameters for one dataset geometry upsert."""

    return {
        "dataset_id": str(record["dataset_id"]),
        "block_id": record.get("block_id"),
        "source_uri": str(record["source_uri"]),
        "bbox": json_adapter(record.get("bbox")) if record.get("bbox") else None,
        "record": json_adapter(dict(record)),
        "geometry": geometry,
    }


def geojson_text(value: Any) -> str | None:
    """Serialize a GeoJSON mapping for PostGIS GeoJSON constructors."""

    if isinstance(value, Mapping):
        return json.dumps(dict(value), sort_keys=True)
    return None


def load_related(
    connection: Any,
    schema: str,
    table: str,
    dataset_id: str,
) -> list[dict[str, Any]]:
    """Load related JSON records for one dataset from a live catalog table."""

    with connection.cursor() as cursor:
        cursor.execute(
            f"select record from {schema}.{table} where dataset_id = %s order by 1",
            (dataset_id,),
        )
        rows = cursor.fetchall()
    return [dict(row[0]) for row in rows]


def upsert_boundary(connection: Any, schema: str, boundary: Mapping[str, Any]) -> str:
    """Upsert a vineyard boundary geometry and append an audit entry."""

    payload = dict(boundary)
    boundary_id = str(payload["boundary_id"])
    previous = previous_boundary(connection, schema, boundary_id)
    with connection, connection.cursor() as cursor:
        cursor.execute(
            f"""
            insert into {schema}.map_catalog_boundaries (
                boundary_id, boundary_type, boundary_name, source_uri, bbox,
                record, geom, created_at, updated_at
            )
            values (
                %(boundary_id)s, %(boundary_type)s, %(boundary_name)s,
                %(source_uri)s, %(bbox)s, %(record)s,
                ST_SetSRID(ST_GeomFromGeoJSON(%(geometry)s), 4326),
                now(), now()
            )
            on conflict (boundary_id) do update set
                boundary_type = excluded.boundary_type,
                boundary_name = excluded.boundary_name,
                source_uri = excluded.source_uri,
                bbox = excluded.bbox,
                record = excluded.record,
                geom = excluded.geom,
                updated_at = now()
            """,
            boundary_params(payload),
        )
        write_audit(
            cursor,
            schema,
            "boundary",
            boundary_id,
            "boundary_loaded" if previous is None else "boundary_updated",
            payload,
            previous,
        )
    return f"postgresql://{schema}.map_catalog_boundaries/{boundary_id}"


def upsert_sensor(connection: Any, schema: str, sensor: Mapping[str, Any]) -> str:
    """Upsert a sensor point location and append an audit entry."""

    payload = dict(sensor)
    sensor_id = str(payload["sensor_id"])
    previous = previous_sensor(connection, schema, sensor_id)
    with connection, connection.cursor() as cursor:
        cursor.execute(
            f"""
            insert into {schema}.map_catalog_sensors (
                sensor_id, sensor_name, block_id, dev_eui, source_uri,
                coordinate_source, record, geom, created_at, updated_at
            )
            values (
                %(sensor_id)s, %(sensor_name)s, %(block_id)s, %(dev_eui)s,
                %(source_uri)s, %(coordinate_source)s, %(record)s,
                ST_SetSRID(ST_GeomFromGeoJSON(%(geometry)s), 4326),
                now(), now()
            )
            on conflict (sensor_id) do update set
                sensor_name = excluded.sensor_name,
                block_id = excluded.block_id,
                dev_eui = excluded.dev_eui,
                source_uri = excluded.source_uri,
                coordinate_source = excluded.coordinate_source,
                record = excluded.record,
                geom = excluded.geom,
                updated_at = now()
            """,
            sensor_params(payload),
        )
        write_audit(
            cursor,
            schema,
            "sensor",
            sensor_id,
            "sensor_loaded" if previous is None else "sensor_updated",
            payload,
            previous,
        )
    return f"postgresql://{schema}.map_catalog_sensors/{sensor_id}"


def upsert_stac_collections(
    connection: Any,
    schema: str,
    collections: list[Mapping[str, Any]],
) -> list[str]:
    """Upsert STAC collections through pgSTAC and audit each collection write."""

    paths = []
    with connection, connection.cursor() as cursor:
        for collection in collections:
            payload = dict(collection)
            collection_id = str(payload["id"])
            previous = pgstac_collection(cursor, collection_id)
            function = "update_collection" if previous is not None else "create_collection"
            cursor.execute(
                f"select pgstac.{function}(%s::jsonb)",
                (json_adapter(payload),),
            )
            write_audit(
                cursor,
                schema,
                "stac_collection",
                collection_id,
                "stac_collection_saved",
                payload,
                previous,
            )
            paths.append(f"pgstac.collections/{collection_id}")
    return paths


def upsert_stac_item(connection: Any, schema: str, item: Mapping[str, Any]) -> str:
    """Upsert a STAC item through pgSTAC and append a matching audit entry."""

    payload = dict(item)
    item_id = str(payload["id"])
    collection_id = str(payload["collection"])
    with connection, connection.cursor() as cursor:
        previous = pgstac_item(cursor, item_id, collection_id)
        cursor.execute(
            "select pgstac.upsert_item(%s::jsonb)",
            (json_adapter(payload),),
        )
        write_audit(
            cursor,
            schema,
            "stac_item",
            item_id,
            "stac_item_saved",
            payload,
            previous,
        )
    return f"pgstac.items/{collection_id}/{item_id}"


def previous_record(
    cursor: Any,
    schema: str,
    table: str,
    *keys: str,
) -> dict[str, Any] | None:
    """Load the previous record payload for dataset, asset, or product rows."""

    if table == "map_catalog_datasets":
        cursor.execute(
            f"select record from {schema}.{table} where dataset_id = %s",
            (keys[0],),
        )
    elif table == "map_catalog_assets":
        cursor.execute(
            f"""
            select record from {schema}.{table}
            where dataset_id = %s and asset_id = %s
            """,
            (keys[0], keys[1]),
        )
    else:
        cursor.execute(
            f"""
            select record from {schema}.{table}
            where dataset_id = %s and product_name = %s
            """,
            (keys[0], keys[1]),
        )
    row = cursor.fetchone()
    return dict(row[0]) if row else None


def previous_boundary(
    connection: Any,
    schema: str,
    boundary_id: str,
) -> dict[str, Any] | None:
    """Load the previous boundary payload for audit comparison."""

    with connection.cursor() as cursor:
        cursor.execute(
            f"""
            select record from {schema}.map_catalog_boundaries
            where boundary_id = %s
            """,
            (boundary_id,),
        )
        row = cursor.fetchone()
    return dict(row[0]) if row else None


def previous_sensor(
    connection: Any,
    schema: str,
    sensor_id: str,
) -> dict[str, Any] | None:
    """Load the previous sensor payload for audit comparison."""

    with connection.cursor() as cursor:
        cursor.execute(
            f"""
            select record from {schema}.map_catalog_sensors
            where sensor_id = %s
            """,
            (sensor_id,),
        )
        row = cursor.fetchone()
    return dict(row[0]) if row else None


def previous_dataset_geometry(
    cursor: Any,
    schema: str,
    table: str,
    dataset_id: str,
) -> dict[str, Any] | None:
    """Load the previous dataset geometry payload for audit comparison."""

    cursor.execute(
        f"""
        select record from {schema}.{table}
        where dataset_id = %s
        """,
        (dataset_id,),
    )
    row = cursor.fetchone()
    return dict(row[0]) if row else None


def pgstac_collection(cursor: Any, collection_id: str) -> dict[str, Any] | None:
    """Load an existing pgSTAC collection payload."""

    cursor.execute("select pgstac.get_collection(%s)", (collection_id,))
    row = cursor.fetchone()
    return dict(row[0]) if row and row[0] is not None else None


def pgstac_item(
    cursor: Any,
    item_id: str,
    collection_id: str,
) -> dict[str, Any] | None:
    """Load an existing pgSTAC item payload."""

    cursor.execute("select pgstac.get_item(%s, %s)", (item_id, collection_id))
    row = cursor.fetchone()
    return dict(row[0]) if row and row[0] is not None else None


def write_audit(
    cursor: Any,
    schema: str,
    record_type: str,
    record_id: str,
    action: str,
    new_state: Mapping[str, Any],
    previous_state: Mapping[str, Any] | None,
    *,
    created_at: str | None = None,
) -> None:
    """Append one live catalog audit row."""

    cursor.execute(
        f"""
        insert into {schema}.map_catalog_audit (
            record_type, record_id, action, source, previous_state, new_state,
            created_at, updated_at
        )
        values (%s, %s, %s, %s, %s, %s, coalesce(%s::timestamptz, now()), now())
        """,
        (
            record_type,
            record_id,
            action,
            change_source(),
            json_adapter(dict(previous_state)) if previous_state is not None else None,
            json_adapter(new_state),
            created_at,
        ),
    )
