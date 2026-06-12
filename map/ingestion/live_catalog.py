"""PostGIS and pgSTAC-backed catalog store for live map ingestion."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from map.ingestion.contracts import DatasetRecord, validate_dataset_record
from map.ingestion.live_catalog_schema import initialize_live_catalog_schema
from map.ingestion.store_support import change_source, review_reasons


def _json(value: Any) -> Any:
    """Return a psycopg JSON adapter without importing psycopg at module import time."""

    try:
        from psycopg2.extras import Json
    except ImportError:
        return value

    return Json(value)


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
            previous = self._previous_record(cursor, "map_catalog_datasets", record.dataset_id)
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
                _dataset_params(record),
            )
            self._write_audit(
                cursor,
                "dataset",
                record.dataset_id,
                "dataset_registered" if previous is None else "dataset_updated",
                payload,
                previous,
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
            previous = self._previous_record(
                cursor, "map_catalog_assets", dataset_id, asset_id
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
                (dataset_id, asset_id, payload["role"], payload["asset_uri"], _json(payload)),
            )
            self._write_audit(
                cursor,
                "asset",
                f"{dataset_id}/{asset_id}",
                "asset_attached",
                payload,
                previous,
            )
        return f"postgresql://{self.schema}.map_catalog_assets/{dataset_id}/{asset_id}"

    def load_assets(self, dataset_id: str) -> list[dict[str, Any]]:
        """Load asset metadata for one dataset."""

        return self._load_related("map_catalog_assets", dataset_id)

    def save_product(self, dataset_id: str, product: Mapping[str, Any]) -> str:
        """Upsert processed-product metadata and append an audit entry."""

        payload = dict(product)
        product_name = str(payload["product_name"])
        with self.connection, self.connection.cursor() as cursor:
            previous = self._previous_record(
                cursor, "map_catalog_products", dataset_id, product_name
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
                (dataset_id, product_name, payload.get("asset_uri"), _json(payload)),
            )
            self._write_audit(
                cursor,
                "product",
                f"{dataset_id}/{product_name}",
                "asset_processed",
                payload,
                previous,
            )
        return f"postgresql://{self.schema}.map_catalog_products/{dataset_id}/{product_name}"

    def load_products(self, dataset_id: str) -> list[dict[str, Any]]:
        """Load processed products for one dataset."""

        return self._load_related("map_catalog_products", dataset_id)

    def save_stac_collections(self, collections: Sequence[Mapping[str, Any]]) -> list[str]:
        """Upsert STAC collections through pgSTAC and audit each collection write."""

        paths = []
        with self.connection, self.connection.cursor() as cursor:
            for collection in collections:
                payload = dict(collection)
                collection_id = str(payload["id"])
                previous = self._pgstac_collection(cursor, collection_id)
                function = "update_collection" if previous is not None else "create_collection"
                cursor.execute(f"select pgstac.{function}(%s::jsonb)", (_json(payload),))
                self._write_audit(
                    cursor,
                    "stac_collection",
                    collection_id,
                    "stac_collection_saved",
                    payload,
                    previous,
                )
                paths.append(f"pgstac.collections/{collection_id}")
        return paths

    def save_stac_item(self, item: Mapping[str, Any]) -> str:
        """Upsert a STAC item through pgSTAC and append a matching audit entry."""

        payload = dict(item)
        item_id = str(payload["id"])
        collection_id = str(payload["collection"])
        with self.connection, self.connection.cursor() as cursor:
            previous = self._pgstac_item(cursor, item_id, collection_id)
            cursor.execute("select pgstac.upsert_item(%s::jsonb)", (_json(payload),))
            self._write_audit(
                cursor,
                "stac_item",
                item_id,
                "stac_item_saved",
                payload,
                previous,
            )
        return f"pgstac.items/{collection_id}/{item_id}"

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
            self._write_audit(
                cursor,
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
            self._write_audit(
                cursor,
                record_type,
                record_id,
                action,
                dict(new_state),
                previous_state,
                created_at=created_at,
            )

    def _load_related(self, table: str, dataset_id: str) -> list[dict[str, Any]]:
        with self.connection.cursor() as cursor:
            cursor.execute(
                f"select record from {self.schema}.{table} where dataset_id = %s order by 1",
                (dataset_id,),
            )
            rows = cursor.fetchall()
        return [dict(row[0]) for row in rows]

    def _previous_record(self, cursor: Any, table: str, *keys: str) -> dict[str, Any] | None:
        if table == "map_catalog_datasets":
            cursor.execute(
                f"select record from {self.schema}.{table} where dataset_id = %s",
                (keys[0],),
            )
        elif table == "map_catalog_assets":
            cursor.execute(
                f"""
                select record from {self.schema}.{table}
                where dataset_id = %s and asset_id = %s
                """,
                (keys[0], keys[1]),
            )
        else:
            cursor.execute(
                f"""
                select record from {self.schema}.{table}
                where dataset_id = %s and product_name = %s
                """,
                (keys[0], keys[1]),
            )
        row = cursor.fetchone()
        return dict(row[0]) if row else None

    def _pgstac_collection(self, cursor: Any, collection_id: str) -> dict[str, Any] | None:
        cursor.execute("select pgstac.get_collection(%s)", (collection_id,))
        row = cursor.fetchone()
        return dict(row[0]) if row and row[0] is not None else None

    def _pgstac_item(
        self, cursor: Any, item_id: str, collection_id: str
    ) -> dict[str, Any] | None:
        cursor.execute("select pgstac.get_item(%s, %s)", (item_id, collection_id))
        row = cursor.fetchone()
        return dict(row[0]) if row and row[0] is not None else None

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
            (record.dataset_id, _json(reasons), _json(record.to_dict())),
        )
        self._write_audit(
            cursor,
            "review",
            record.dataset_id,
            "review_queued",
            payload,
            None,
        )

    def _write_audit(
        self,
        cursor: Any,
        record_type: str,
        record_id: str,
        action: str,
        new_state: Mapping[str, Any],
        previous_state: Mapping[str, Any] | None,
        *,
        created_at: str | None = None,
    ) -> None:
        cursor.execute(
            f"""
            insert into {self.schema}.map_catalog_audit (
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
                _json(dict(previous_state)) if previous_state is not None else None,
                _json(new_state),
                created_at,
            ),
        )


def _dataset_params(record: DatasetRecord) -> dict[str, Any]:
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
        "bbox": _json(payload.get("bbox")) if payload.get("bbox") else None,
        "record": _json(payload),
        "geometry": _geojson_text(payload.get("geometry")),
        "capture_path": _geojson_text(payload.get("capture_path")),
        "footprint": _geojson_text(payload.get("footprint")),
        "created_at": payload["created_at"],
        "updated_at": payload["updated_at"],
        "processed_date": payload["processed_date"],
    }


def _geojson_text(value: Any) -> str | None:
    if isinstance(value, Mapping):
        import json

        return json.dumps(dict(value), sort_keys=True)
    return None
