"""Own live catalog audit persistence and shared SQL lookup helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from map.ingestion.catalog_audit import catalog_change_source as _catalog_change_source
from map.ingestion.live_catalog_sql_params import (
    boundary_params as _boundary_params,
    json_adapter as _json_adapter,
    sensor_params as _sensor_params,
)

_PREVIOUS_RECORD_KEY_COLUMNS: dict[str, tuple[str, ...]] = {
    "map_catalog_datasets": ("dataset_id",),
    "map_catalog_assets": ("dataset_id", "asset_id"),
    "map_catalog_products": ("dataset_id", "product_name"),
}


@dataclass(frozen=True)
class LiveCatalogAudit:
    """Append live catalog events and audit records through PostGIS.

    Attributes:
        connection: Open psycopg2-compatible connection.
        schema: Trusted live catalog schema name.
    """

    connection: Any
    schema: str

    def write_event(
        self,
        event_type: str,
        dataset_id: str,
        payload: Mapping[str, Any],
        *,
        previous_state: Mapping[str, Any] | None = None,
        record_type: str = "dataset",
        record_id: str | None = None,
    ) -> None:
        """Append a catalog event as one live audit row.

        Args:
            event_type: Stable mutation action name.
            dataset_id: Dataset associated with the event.
            payload: New JSON-compatible record state.
            previous_state: Optional state replaced by the mutation.
            record_type: Logical catalog record category.
            record_id: Optional record identity distinct from ``dataset_id``.
        """

        self.write_record(
            record_type,
            record_id or dataset_id,
            event_type,
            payload,
            previous_state=previous_state,
        )

    def write_record(
        self,
        record_type: str,
        record_id: str,
        action: str,
        new_state: Mapping[str, Any],
        *,
        previous_state: Mapping[str, Any] | None = None,
        created_at: str | None = None,
    ) -> None:
        """Append one previous-state-aware live catalog audit row.

        Args:
            record_type: Logical catalog record category.
            record_id: Stable record identity within the category.
            action: Mutation action recorded for the change.
            new_state: JSON-compatible state after the mutation.
            previous_state: Optional state replaced by the mutation.
            created_at: Optional explicit event timestamp.
        """

        with self.connection, self.connection.cursor() as cursor:
            write_audit(
                cursor,
                self.schema,
                record_type,
                record_id,
                action,
                dict(new_state),
                previous_state,
                created_at=created_at,
            )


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
    """Upsert a typed boundary geometry and append an audit entry."""

    payload = dict(boundary)
    boundary_id = str(payload["boundary_id"])
    return _upsert_audited_record(
        connection,
        schema,
        table="map_catalog_boundaries",
        record_type="boundary",
        record_id=boundary_id,
        key_columns=("boundary_id",),
        key_values=(boundary_id,),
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
    """Delete superseded same-name rows after typed boundary upserts.

    A row is removed only when its name exists in the current source and its ID or type
    disagrees with the newly upserted record. This repairs the former all-vineyard-block import
    without turning the loader into a general destructive mirror.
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
            write_audit(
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
    """Upsert a sensor point location and append an audit entry."""

    payload = dict(sensor)
    sensor_id = str(payload["sensor_id"])
    return _upsert_audited_record(
        connection,
        schema,
        table="map_catalog_sensors",
        record_type="sensor",
        record_id=sensor_id,
        key_columns=("sensor_id",),
        key_values=(sensor_id,),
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


def previous_record(
    cursor: Any,
    schema: str,
    table: str,
    *keys: str,
) -> dict[str, Any] | None:
    """Load the previous record payload for dataset, asset, or product rows."""

    return _previous_record_by_columns(
        cursor,
        schema,
        table,
        _PREVIOUS_RECORD_KEY_COLUMNS[table],
        keys,
    )


def previous_dataset_geometry(
    cursor: Any,
    schema: str,
    table: str,
    dataset_id: str,
) -> dict[str, Any] | None:
    """Load the previous dataset geometry payload for audit comparison."""

    return _previous_record_by_columns(
        cursor,
        schema,
        table,
        ("dataset_id",),
        (dataset_id,),
    )


def _upsert_audited_record(
    connection: Any,
    schema: str,
    *,
    table: str,
    record_type: str,
    record_id: str,
    key_columns: tuple[str, ...],
    key_values: tuple[str, ...],
    insert_action: str,
    update_action: str,
    payload: Mapping[str, Any],
    query: str,
    params: Any,
) -> str:
    """Upsert one live catalog record and append its audit row."""

    with connection, connection.cursor() as cursor:
        previous = _previous_record_by_columns(
            cursor,
            schema,
            table,
            key_columns,
            key_values,
        )
        cursor.execute(query, params)
        write_audit(
            cursor,
            schema,
            record_type,
            record_id,
            insert_action if previous is None else update_action,
            payload,
            previous,
        )
    return f"postgresql://{schema}.{table}/{record_id}"


def _previous_record_by_columns(
    cursor: Any,
    schema: str,
    table: str,
    columns: tuple[str, ...],
    keys: tuple[str, ...],
) -> dict[str, Any] | None:
    """Load one previous record payload by its key columns."""

    if len(columns) != len(keys):
        raise ValueError(f"{table} lookup expected {len(columns)} key(s), got {len(keys)}")
    where_clause = " and ".join(f"{column} = %s" for column in columns)
    cursor.execute(
        f"select record from {schema}.{table} where {where_clause}",
        keys,
    )
    row = cursor.fetchone()
    return dict(row[0]) if row else None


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
            _catalog_change_source(),
            _json_adapter(dict(previous_state)) if previous_state is not None else None,
            _json_adapter(new_state),
            created_at,
        ),
    )


__all__ = [
    "LiveCatalogAudit",
    "load_related",
    "previous_dataset_geometry",
    "previous_record",
    "reconcile_boundary_taxonomy",
    "upsert_boundary",
    "upsert_sensor",
    "write_audit",
]
