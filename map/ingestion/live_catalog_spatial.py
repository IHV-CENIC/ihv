"""Persist live boundary and sensor projections with matching audit records.

This module owns the spatial rows exposed directly by :class:`LiveCatalogStore`. Generic
record queries, audit serialization, and pure SQL parameter construction remain separate
dependencies.
"""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from map.ingestion.live_catalog_audit import write_audit as _write_audit
from map.ingestion.live_catalog_record_queries import previous_record as _previous_record
from map.ingestion.live_catalog_sql_params import (
    boundary_params as _boundary_params,
    sensor_params as _sensor_params,
)


def upsert_boundary(connection: Any, schema: str, boundary: Mapping[str, Any]) -> str:
    """Upsert a typed boundary geometry and append its audit entry.

    Args:
        connection: Open Postgres connection that owns the transaction.
        schema: Trusted live catalog schema name.
        boundary: Parsed boundary payload with a stable ID and GeoJSON geometry.

    Returns:
        Stable Postgres-style boundary URI.
    """

    payload = dict(boundary)
    boundary_id = str(payload["boundary_id"])
    return _upsert_audited_record(
        connection,
        schema,
        table="map_catalog_boundaries",
        record_type="boundary",
        record_id=boundary_id,
        key_column="boundary_id",
        insert_action="boundary_loaded",
        update_action="boundary_updated",
        payload=payload,
        query=f"""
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
        params=_boundary_params(payload),
    )


def reconcile_boundary_taxonomy(
    connection: Any,
    schema: str,
    boundaries: Sequence[Mapping[str, Any]],
) -> list[str]:
    """Delete and audit superseded same-name boundary rows.

    A row is removed only when its name exists in the current source and its ID or type
    disagrees with the newly upserted record. This repairs the former all-vineyard-block import
    without turning the loader into a general destructive mirror.

    Args:
        connection: Open Postgres connection that owns the transaction.
        schema: Trusted live catalog schema name.
        boundaries: Current typed boundary records.

    Returns:
        Removed boundary IDs in database traversal order.
    """

    expected = {
        str(boundary["boundary_name"]): (
            str(boundary["boundary_id"]),
            str(boundary["boundary_type"]),
        )
        for boundary in boundaries
    }
    if not expected:
        return []
    removed: list[str] = []
    with connection, connection.cursor() as cursor:
        cursor.execute(
            f"select boundary_id, boundary_name, boundary_type, record "
            f"from {schema}.map_catalog_boundaries where boundary_name = any(%s)",
            (list(expected),),
        )
        for boundary_id, boundary_name, boundary_type, record in cursor.fetchall():
            expected_id, expected_type = expected[str(boundary_name)]
            if str(boundary_id) == expected_id and str(boundary_type) == expected_type:
                continue
            cursor.execute(
                f"delete from {schema}.map_catalog_boundaries where boundary_id = %s",
                (boundary_id,),
            )
            _write_audit(
                cursor,
                schema,
                "boundary",
                str(boundary_id),
                "misclassified_boundary_removed",
                {
                    "boundary_id": boundary_id,
                    "boundary_name": boundary_name,
                    "boundary_type": boundary_type,
                    "deleted": True,
                },
                dict(record),
            )
            removed.append(str(boundary_id))
    return removed


def upsert_sensor(connection: Any, schema: str, sensor: Mapping[str, Any]) -> str:
    """Upsert a sensor point location and append its audit entry.

    Args:
        connection: Open Postgres connection that owns the transaction.
        schema: Trusted live catalog schema name.
        sensor: Parsed sensor payload with a stable ID and GeoJSON geometry.

    Returns:
        Stable Postgres-style sensor URI.
    """

    payload = dict(sensor)
    sensor_id = str(payload["sensor_id"])
    return _upsert_audited_record(
        connection,
        schema,
        table="map_catalog_sensors",
        record_type="sensor",
        record_id=sensor_id,
        key_column="sensor_id",
        insert_action="sensor_loaded",
        update_action="sensor_updated",
        payload=payload,
        query=f"""
            insert into {schema}.map_catalog_sensors (
                sensor_id, sensor_name, block_id, dev_eui, source_uri,
                coordinate_source, altitude_asl_m, record, geom, created_at, updated_at
            )
            values (
                %(sensor_id)s, %(sensor_name)s, %(block_id)s, %(dev_eui)s,
                %(source_uri)s, %(coordinate_source)s, %(altitude_asl_m)s, %(record)s,
                ST_SetSRID(ST_GeomFromGeoJSON(%(geometry)s), 4326),
                now(), now()
            )
            on conflict (sensor_id) do update set
                sensor_name = excluded.sensor_name,
                block_id = excluded.block_id,
                dev_eui = excluded.dev_eui,
                source_uri = excluded.source_uri,
                coordinate_source = excluded.coordinate_source,
                altitude_asl_m = excluded.altitude_asl_m,
                record = excluded.record,
                geom = excluded.geom,
                updated_at = now()
            """,
        params=_sensor_params(payload),
    )


def _upsert_audited_record(
    connection: Any,
    schema: str,
    *,
    table: str,
    record_type: str,
    record_id: str,
    key_column: str,
    insert_action: str,
    update_action: str,
    payload: Mapping[str, Any],
    query: str,
    params: Any,
) -> str:
    """Upsert one spatial record and append its previous-state-aware audit row.

    Args:
        connection: Open Postgres connection that owns the transaction.
        schema: Trusted live catalog schema name.
        table: Trusted spatial table name.
        record_type: Logical audit record category.
        record_id: Stable spatial-record identity.
        key_column: Trusted primary-key column for the previous-state lookup.
        insert_action: Audit action used when no prior row exists.
        update_action: Audit action used when a prior row exists.
        payload: New JSON-compatible record state.
        query: Parameterized upsert SQL.
        params: Driver parameters for ``query``.

    Returns:
        Stable Postgres-style record URI.
    """

    with connection, connection.cursor() as cursor:
        previous = _previous_record(
            cursor,
            schema,
            table,
            (key_column,),
            (record_id,),
        )
        cursor.execute(query, params)
        _write_audit(
            cursor,
            schema,
            record_type,
            record_id,
            insert_action if previous is None else update_action,
            payload,
            previous,
        )
    return f"postgresql://{schema}.{table}/{record_id}"


__all__ = ["reconcile_boundary_taxonomy", "upsert_boundary", "upsert_sensor"]
