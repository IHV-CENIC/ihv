"""Persist live boundary and sensor projections with matching audit records.

This module owns the spatial rows exposed directly by :class:`LiveCatalogStore`. Generic
record queries, audit serialization, and pure SQL parameter construction remain separate
dependencies.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal, Mapping, Sequence

from ingestion.catalog.live_catalog_audit import write_audit as _write_audit
from ingestion.catalog.live_catalog_record_queries import previous_record as _previous_record
from ingestion.catalog.live_catalog_sql_params import (
    boundary_params as _boundary_params,
    sensor_params as _sensor_params,
)

SpatialRecordKind = Literal["boundary", "sensor"]
"""Supported live spatial-record projection kinds."""

_BOUNDARY_UPSERT_QUERY = """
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
            """

_SENSOR_UPSERT_QUERY = """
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
            """


@dataclass(frozen=True)
class _SpatialRecordSpec:
    """Describe one live spatial table and its audited upsert policy.

    Attributes:
        table: Trusted PostGIS table containing the selected projection.
        key_column: Stable record-identity column used for lookup and URI rendering.
        insert_action: Audit action for a newly inserted row.
        update_action: Audit action for a replaced row.
        query_template: Parameterized upsert SQL with one trusted ``schema`` placeholder.
        params_builder: Pure adapter from the record payload to driver parameters.
    """

    table: str
    key_column: str
    insert_action: str
    update_action: str
    query_template: str
    params_builder: Callable[[Mapping[str, Any]], dict[str, Any]]


_SPATIAL_RECORD_SPECS: dict[SpatialRecordKind, _SpatialRecordSpec] = {
    "boundary": _SpatialRecordSpec(
        table="map_catalog_boundaries",
        key_column="boundary_id",
        insert_action="boundary_loaded",
        update_action="boundary_updated",
        query_template=_BOUNDARY_UPSERT_QUERY,
        params_builder=_boundary_params,
    ),
    "sensor": _SpatialRecordSpec(
        table="map_catalog_sensors",
        key_column="sensor_id",
        insert_action="sensor_loaded",
        update_action="sensor_updated",
        query_template=_SENSOR_UPSERT_QUERY,
        params_builder=_sensor_params,
    ),
}


def upsert_spatial_record(
    connection: Any,
    schema: str,
    record: Mapping[str, Any],
    *,
    kind: SpatialRecordKind,
) -> str:
    """Upsert one selected spatial projection and append its audit entry.

    Args:
        connection: Open Postgres connection that owns the transaction.
        schema: Trusted live catalog schema name.
        record: Parsed boundary or sensor payload with a stable ID and GeoJSON geometry.
        kind: Boundary-polygon or sensor-point projection to persist.

    Returns:
        Stable Postgres-style URI for the selected spatial record.

    Raises:
        KeyError: If the selected record lacks a required field.
        ValueError: If ``kind`` does not identify a supported spatial projection.
    """

    try:
        spec = _SPATIAL_RECORD_SPECS[kind]
    except KeyError as error:
        raise ValueError(f"unsupported spatial record kind: {kind}") from error

    payload = dict(record)
    record_id = str(payload[spec.key_column])
    with connection, connection.cursor() as cursor:
        previous = _previous_record(
            cursor,
            schema,
            spec.table,
            (spec.key_column,),
            (record_id,),
        )
        cursor.execute(
            spec.query_template.format(schema=schema),
            spec.params_builder(payload),
        )
        _write_audit(
            cursor,
            schema,
            kind,
            record_id,
            spec.insert_action if previous is None else spec.update_action,
            payload,
            previous,
        )
    return f"postgresql://{schema}.{spec.table}/{record_id}"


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


__all__ = [
    "SpatialRecordKind",
    "reconcile_boundary_taxonomy",
    "upsert_spatial_record",
]
