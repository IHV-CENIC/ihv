"""Own dataset lifecycle and review persistence for the live map catalog.

``LiveDatasetCatalog`` is the backend component used by ingestion workflows;
``save_live_dataset`` retains the transactional PostGIS implementation. SQL,
geometry-parameter, JSON, and review policy remain direct dependencies rather than exports.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from map.ingestion.dataset_contracts import (
    DatasetRecord as _DatasetRecord,
    dataset_review_reasons as _dataset_review_reasons,
    validate_dataset_record as _validate_dataset_record,
)
from map.ingestion.live_catalog_audit import write_audit as _write_audit
from map.ingestion.live_catalog_record_queries import previous_record as _previous_record
from map.ingestion.live_catalog_sql_params import (
    dataset_geometry_params as _dataset_geometry_params,
    dataset_params as _dataset_params,
    geojson_text as _geojson_text,
    json_adapter as _json_adapter,
)


@dataclass(frozen=True)
class LiveDatasetCatalog:
    """Persist and load dataset lifecycle records through PostGIS.

    Attributes:
        connection: Open psycopg2-compatible connection.
        schema: Trusted live catalog schema name.
    """

    connection: Any
    schema: str

    def save(self, record: _DatasetRecord) -> str:
        """Upsert a registered dataset and its derived review and geometry records.

        Args:
            record: Validated dataset to persist.

        Returns:
            Stable Postgres-style dataset URI.
        """

        return save_live_dataset(self.connection, self.schema, record)

    def update(self, record: _DatasetRecord) -> str:
        """Persist an updated dataset using the same audited upsert.

        Args:
            record: Validated dataset state replacing the prior record.

        Returns:
            Stable Postgres-style dataset URI.
        """

        return save_live_dataset(self.connection, self.schema, record)

    def load(self, dataset_id: str) -> _DatasetRecord:
        """Load one validated dataset from the live catalog.

        Args:
            dataset_id: Stable dataset identifier.

        Returns:
            Validated persisted dataset.

        Raises:
            FileNotFoundError: If no matching live dataset exists.
        """

        with self.connection.cursor() as cursor:
            cursor.execute(
                f"select record from {self.schema}.map_catalog_datasets where dataset_id = %s",
                (dataset_id,),
            )
            row = cursor.fetchone()
        if row is None:
            raise FileNotFoundError(dataset_id)
        return _validate_dataset_record(row[0])

    def list(self) -> list[_DatasetRecord]:
        """Load every live dataset in stable dataset-ID order.

        Returns:
            Validated live catalog datasets.
        """

        with self.connection.cursor() as cursor:
            cursor.execute(
                f"select record from {self.schema}.map_catalog_datasets order by dataset_id"
            )
            rows = cursor.fetchall()
        return [_validate_dataset_record(row[0]) for row in rows]


def save_live_dataset(connection: Any, schema: str, record: _DatasetRecord) -> str:
    """Upsert a dataset row, spatial geometries, review row, and audit entry.

    Args:
        connection: Open Postgres connection that owns the transaction.
        schema: Trusted live catalog schema name.
        record: Validated dataset state to persist.

    Returns:
        Stable Postgres-style dataset URI.
    """

    payload = record.to_dict()
    with connection, connection.cursor() as cursor:
        previous = _previous_record(
            cursor,
            schema,
            "map_catalog_datasets",
            ("dataset_id",),
            (record.dataset_id,),
        )
        cursor.execute(
            f"""
            insert into {schema}.map_catalog_datasets (
                dataset_id, asset_class, modality, block_id, capture_start, capture_end,
                processing_state, storage_uri, bbox, record, geom, capture_path, footprint,
                created_at, updated_at, processed_date
            )
            values (
                %(dataset_id)s, %(asset_class)s, %(modality)s, %(block_id)s,
                %(capture_start)s, %(capture_end)s, %(processing_state)s, %(storage_uri)s,
                %(bbox)s, %(record)s,
                ST_SetSRID(ST_GeomFromGeoJSON(%(geometry)s), 4326),
                ST_SetSRID(ST_GeomFromGeoJSON(%(capture_path)s), 4326),
                ST_SetSRID(ST_GeomFromGeoJSON(%(footprint)s), 4326),
                %(created_at)s, %(updated_at)s, %(processed_date)s
            )
            on conflict (dataset_id) do update set
                asset_class = excluded.asset_class,
                modality = excluded.modality,
                block_id = excluded.block_id,
                capture_start = excluded.capture_start,
                capture_end = excluded.capture_end,
                processing_state = excluded.processing_state,
                storage_uri = excluded.storage_uri,
                bbox = excluded.bbox,
                record = excluded.record,
                geom = excluded.geom,
                capture_path = excluded.capture_path,
                footprint = excluded.footprint,
                updated_at = excluded.updated_at,
                processed_date = excluded.processed_date
            """,
            _dataset_params(record),
        )
        _write_audit(
            cursor,
            schema,
            "dataset",
            record.dataset_id,
            "dataset_registered" if previous is None else "dataset_updated",
            payload,
            previous,
        )
        _upsert_dataset_geometry(
            cursor,
            schema,
            record,
            payload,
            table="map_catalog_capture_paths",
            field="capture_path",
            record_type="capture_path",
            action="capture_path_saved",
        )
        _upsert_dataset_geometry(
            cursor,
            schema,
            record,
            payload,
            table="map_catalog_dataset_footprints",
            field="footprint",
            record_type="dataset_footprint",
            action="dataset_footprint_saved",
        )
        reasons = _dataset_review_reasons(record)
        if reasons:
            _upsert_review(cursor, schema, record, reasons)
    return f"postgresql://{schema}.map_catalog_datasets/{record.dataset_id}"


def _upsert_dataset_geometry(
    cursor: Any,
    schema: str,
    record: _DatasetRecord,
    payload: Mapping[str, Any],
    *,
    table: str,
    field: str,
    record_type: str,
    action: str,
) -> None:
    """Upsert one dataset geometry side table and append its audit row.

    Args:
        cursor: Open database cursor participating in the dataset transaction.
        schema: Trusted live catalog schema name.
        record: Dataset that owns the geometry.
        payload: Serialized dataset fields containing the geometry.
        table: Trusted geometry side-table name.
        field: Dataset payload field containing GeoJSON.
        record_type: Logical audit record category.
        action: Audit action for the geometry write.
    """

    geometry = _geojson_text(payload.get(field))
    if geometry is None:
        return
    previous = _previous_record(
        cursor,
        schema,
        table,
        ("dataset_id",),
        (record.dataset_id,),
    )
    geometry_record = {
        "dataset_id": record.dataset_id,
        "geometry_role": field,
        "block_id": record.block_id,
        "source_uri": str(payload["storage_uri"]),
        "bbox": payload.get("bbox"),
        "geometry": payload[field],
    }
    cursor.execute(
        f"""
        insert into {schema}.{table} (
            dataset_id, block_id, source_uri, bbox, record, geom,
            created_at, updated_at
        )
        values (
            %(dataset_id)s, %(block_id)s, %(source_uri)s, %(bbox)s,
            %(record)s, ST_SetSRID(ST_GeomFromGeoJSON(%(geometry)s), 4326),
            now(), now()
        )
        on conflict (dataset_id) do update set
            block_id = excluded.block_id,
            source_uri = excluded.source_uri,
            bbox = excluded.bbox,
            record = excluded.record,
            geom = excluded.geom,
            updated_at = now()
        """,
        _dataset_geometry_params(geometry_record, geometry),
    )
    _write_audit(
        cursor,
        schema,
        record_type,
        record.dataset_id,
        action,
        geometry_record,
        previous,
    )


def _upsert_review(
    cursor: Any,
    schema: str,
    record: _DatasetRecord,
    reasons: list[str],
) -> None:
    """Upsert one review-queue row and append its audit record."""

    payload = {
        "dataset_id": record.dataset_id,
        "reasons": reasons,
        "record": record.to_dict(),
    }
    cursor.execute(
        f"""
        insert into {schema}.map_catalog_review_queue (
            dataset_id, reasons, record, created_at, updated_at
        )
        values (%s, %s, %s, now(), now())
        on conflict (dataset_id) do update set
            reasons = excluded.reasons,
            record = excluded.record,
            updated_at = now()
        """,
        (
            record.dataset_id,
            _json_adapter(reasons),
            _json_adapter(record.to_dict()),
        ),
    )
    _write_audit(
        cursor,
        schema,
        "review",
        record.dataset_id,
        "review_queued",
        payload,
        None,
    )


__all__ = ["LiveDatasetCatalog", "save_live_dataset"]
