"""PostGIS and pgSTAC-backed catalog store for live map ingestion."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from map.ingestion.contracts import DatasetRecord, validate_dataset_record
from map.ingestion.live_catalog_schema import initialize_live_catalog_schema
from map.ingestion.live_catalog_sql import (
    dataset_geometry_params,
    dataset_params,
    geojson_text,
    json_adapter,
    load_related,
    previous_dataset_geometry,
    previous_record,
    upsert_boundary,
    upsert_sensor,
    upsert_stac_collections,
    upsert_stac_item,
    write_audit,
)
from map.ingestion.store_support import review_reasons


def _connect(**kwargs: Any) -> Any:
    """Open a psycopg2 connection, importing psycopg only for live store usage."""

    import psycopg2

    return psycopg2.connect(**kwargs)


@dataclass(frozen=True)
class LiveCatalogStore:
    """Catalog writer backed by PostGIS spatial tables and pgSTAC.

    The public methods mirror :class:`map.ingestion.store.CatalogStore` so the ingestion
    pipeline can switch from report-local JSON storage to live catalog persistence without
    changing registration code.
    """

    connection: Any
    schema: str = "gis"

    @classmethod
    def from_env(cls) -> "LiveCatalogStore":
        """Create a live catalog store from standard Postgres environment variables."""

        return cls(
            _connect(
                host=os.environ.get("POSTGRES_HOST") or os.environ.get("PGHOST", "localhost"),
                port=int(os.environ.get("PGPORT", "5432")),
                dbname=os.environ.get("POSTGRES_DB") or os.environ.get("PGDATABASE"),
                user=os.environ.get("POSTGRES_USER") or os.environ.get("PGUSER"),
                password=os.environ.get("POSTGRES_PASSWORD") or os.environ.get("PGPASSWORD"),
            )
        )

    def close(self) -> None:
        """Close the underlying database connection."""

        self.connection.close()

    def initialize(self) -> None:
        """Create live catalog tables and indexes if they do not already exist."""

        with self.connection, self.connection.cursor() as cursor:
            initialize_live_catalog_schema(cursor, self.schema)

    def save_dataset(self, record: DatasetRecord) -> str:
        """Upsert a dataset row, spatial geometries, review row, and audit entry."""

        payload = record.to_dict()
        with self.connection, self.connection.cursor() as cursor:
            previous = previous_record(
                cursor,
                self.schema,
                "map_catalog_datasets",
                record.dataset_id,
            )
            cursor.execute(
                f"""
                insert into {self.schema}.map_catalog_datasets (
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
                dataset_params(record),
            )
            write_audit(
                cursor,
                self.schema,
                "dataset",
                record.dataset_id,
                "dataset_registered" if previous is None else "dataset_updated",
                payload,
                previous,
            )
            self._upsert_dataset_geometry(
                cursor,
                record,
                payload,
                table="map_catalog_capture_paths",
                field="capture_path",
                record_type="capture_path",
                action="capture_path_saved",
            )
            self._upsert_dataset_geometry(
                cursor,
                record,
                payload,
                table="map_catalog_dataset_footprints",
                field="footprint",
                record_type="dataset_footprint",
                action="dataset_footprint_saved",
            )
            reasons = review_reasons(record)
            if reasons:
                self._upsert_review(cursor, record, reasons)
        return f"postgresql://{self.schema}.map_catalog_datasets/{record.dataset_id}"

    def update_dataset(self, record: DatasetRecord) -> str:
        """Update a dataset row while preserving the same audit semantics."""

        return self.save_dataset(record)

    def load_dataset(self, dataset_id: str) -> DatasetRecord:
        """Load a dataset from the live catalog table."""

        with self.connection.cursor() as cursor:
            cursor.execute(
                f"select record from {self.schema}.map_catalog_datasets where dataset_id = %s",
                (dataset_id,),
            )
            row = cursor.fetchone()
        if row is None:
            raise FileNotFoundError(dataset_id)
        return validate_dataset_record(row[0])

    def list_datasets(self) -> list[DatasetRecord]:
        """List live catalog datasets in stable dataset-ID order."""

        with self.connection.cursor() as cursor:
            cursor.execute(
                f"select record from {self.schema}.map_catalog_datasets order by dataset_id"
            )
            rows = cursor.fetchall()
        return [validate_dataset_record(row[0]) for row in rows]

    def save_asset(self, dataset_id: str, asset: Mapping[str, Any]) -> str:
        """Upsert asset metadata and append an audit entry."""

        payload = dict(asset)
        asset_id = str(payload["asset_id"])
        with self.connection, self.connection.cursor() as cursor:
            previous = previous_record(
                cursor,
                self.schema,
                "map_catalog_assets",
                dataset_id,
                asset_id,
            )
            cursor.execute(
                f"""
                insert into {self.schema}.map_catalog_assets (
                    dataset_id, asset_id, role, asset_uri, record, created_at, updated_at
                )
                values (%s, %s, %s, %s, %s, now(), now())
                on conflict (dataset_id, asset_id) do update set
                    role = excluded.role,
                    asset_uri = excluded.asset_uri,
                    record = excluded.record,
                    updated_at = now()
                """,
                (
                    dataset_id,
                    asset_id,
                    payload["role"],
                    payload["asset_uri"],
                    json_adapter(payload),
                ),
            )
            write_audit(
                cursor,
                self.schema,
                "asset",
                f"{dataset_id}/{asset_id}",
                "asset_attached",
                payload,
                previous,
            )
        return f"postgresql://{self.schema}.map_catalog_assets/{dataset_id}/{asset_id}"

    def load_assets(self, dataset_id: str) -> list[dict[str, Any]]:
        """Load asset metadata for one dataset."""

        return load_related(
            self.connection,
            self.schema,
            "map_catalog_assets",
            dataset_id,
        )

    def save_product(self, dataset_id: str, product: Mapping[str, Any]) -> str:
        """Upsert processed-product metadata and append an audit entry."""

        payload = dict(product)
        product_name = str(payload["product_name"])
        with self.connection, self.connection.cursor() as cursor:
            previous = previous_record(
                cursor,
                self.schema,
                "map_catalog_products",
                dataset_id,
                product_name,
            )
            cursor.execute(
                f"""
                insert into {self.schema}.map_catalog_products (
                    dataset_id, product_name, asset_uri, record, created_at, updated_at
                )
                values (%s, %s, %s, %s, now(), now())
                on conflict (dataset_id, product_name) do update set
                    asset_uri = excluded.asset_uri,
                    record = excluded.record,
                    updated_at = now()
                """,
                (dataset_id, product_name, payload.get("asset_uri"), json_adapter(payload)),
            )
            write_audit(
                cursor,
                self.schema,
                "product",
                f"{dataset_id}/{product_name}",
                "asset_processed",
                payload,
                previous,
            )
        return f"postgresql://{self.schema}.map_catalog_products/{dataset_id}/{product_name}"

    def load_products(self, dataset_id: str) -> list[dict[str, Any]]:
        """Load processed products for one dataset."""

        return load_related(
            self.connection,
            self.schema,
            "map_catalog_products",
            dataset_id,
        )

    def save_boundary(self, boundary: Mapping[str, Any]) -> str:
        """Upsert a vineyard boundary geometry and append an audit entry."""

        return upsert_boundary(self.connection, self.schema, boundary)

    def save_sensor(self, sensor: Mapping[str, Any]) -> str:
        """Upsert a sensor point location and append an audit entry."""

        return upsert_sensor(self.connection, self.schema, sensor)

    def save_stac_collections(self, collections: Sequence[Mapping[str, Any]]) -> list[str]:
        """Upsert STAC collections through pgSTAC and audit each collection write."""

        return upsert_stac_collections(self.connection, self.schema, list(collections))

    def save_stac_item(self, item: Mapping[str, Any]) -> str:
        """Upsert a STAC item through pgSTAC and append a matching audit entry."""

        return upsert_stac_item(self.connection, self.schema, item)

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
        """Append the event as a live catalog audit row."""

        with self.connection, self.connection.cursor() as cursor:
            write_audit(
                cursor,
                self.schema,
                record_type,
                record_id or dataset_id,
                event_type,
                dict(payload),
                previous_state,
            )

    def write_audit_record(
        self,
        record_type: str,
        record_id: str,
        action: str,
        new_state: Mapping[str, Any],
        *,
        previous_state: Mapping[str, Any] | None = None,
        created_at: str | None = None,
    ) -> None:
        """Append one live catalog audit row."""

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

    def _upsert_dataset_geometry(
        self,
        cursor: Any,
        record: DatasetRecord,
        payload: Mapping[str, Any],
        *,
        table: str,
        field: str,
        record_type: str,
        action: str,
    ) -> None:
        geometry = geojson_text(payload.get(field))
        if geometry is None:
            return
        previous = previous_dataset_geometry(
            cursor,
            self.schema,
            table,
            record.dataset_id,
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
            insert into {self.schema}.{table} (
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
            dataset_geometry_params(geometry_record, geometry),
        )
        write_audit(
            cursor,
            self.schema,
            record_type,
            record.dataset_id,
            action,
            geometry_record,
            previous,
        )

    def _upsert_review(self, cursor: Any, record: DatasetRecord, reasons: list[str]) -> None:
        payload = {
            "dataset_id": record.dataset_id,
            "reasons": reasons,
            "record": record.to_dict(),
        }
        cursor.execute(
            f"""
            insert into {self.schema}.map_catalog_review_queue (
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
                json_adapter(reasons),
                json_adapter(record.to_dict()),
            ),
        )
        write_audit(
            cursor,
            self.schema,
            "review",
            record.dataset_id,
            "review_queued",
            payload,
            None,
        )
