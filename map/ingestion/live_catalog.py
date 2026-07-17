"""Expose the PostGIS and pgSTAC-backed catalog store for live map ingestion.

``LiveCatalogStore`` is the public adapter; SQL, schema, dataset, and pgSTAC helpers remain
owned by their focused modules and are private implementation dependencies here.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from map.ingestion.dataset_contracts import (
    DatasetRecord as _DatasetRecord,
    validate_dataset_record as _validate_dataset_record,
)
from map.ingestion.live_catalog_datasets import save_live_dataset as _save_live_dataset
from map.ingestion.live_catalog_schema import (
    initialize_live_catalog_schema as _initialize_live_catalog_schema,
)
from map.ingestion.live_catalog_sql_params import json_adapter as _json_adapter
from map.ingestion.live_catalog_sql import (
    load_related as _load_related,
    previous_record as _previous_record,
    upsert_boundary as _upsert_boundary,
    upsert_sensor as _upsert_sensor,
    write_audit as _write_audit,
)
from map.ingestion.live_catalog_stac import (
    upsert_stac_collections as _upsert_stac_collections,
    upsert_stac_item as _upsert_stac_item,
)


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
            _initialize_live_catalog_schema(cursor, self.schema)

    def save_dataset(self, record: _DatasetRecord) -> str:
        """Upsert a dataset row, spatial geometries, review row, and audit entry."""

        return _save_live_dataset(self.connection, self.schema, record)

    def update_dataset(self, record: _DatasetRecord) -> str:
        """Update a dataset row while preserving the same audit semantics."""

        return self.save_dataset(record)

    def load_dataset(self, dataset_id: str) -> _DatasetRecord:
        """Load a dataset from the live catalog table."""

        with self.connection.cursor() as cursor:
            cursor.execute(
                f"select record from {self.schema}.map_catalog_datasets where dataset_id = %s",
                (dataset_id,),
            )
            row = cursor.fetchone()
        if row is None:
            raise FileNotFoundError(dataset_id)
        return _validate_dataset_record(row[0])

    def list_datasets(self) -> list[_DatasetRecord]:
        """List live catalog datasets in stable dataset-ID order."""

        with self.connection.cursor() as cursor:
            cursor.execute(
                f"select record from {self.schema}.map_catalog_datasets order by dataset_id"
            )
            rows = cursor.fetchall()
        return [_validate_dataset_record(row[0]) for row in rows]

    def save_asset(self, dataset_id: str, asset: Mapping[str, Any]) -> str:
        """Upsert asset metadata and append an audit entry."""

        payload = dict(asset)
        asset_id = str(payload["asset_id"])
        with self.connection, self.connection.cursor() as cursor:
            return self._save_related_record(
                cursor,
                dataset_id=dataset_id,
                record_id=asset_id,
                table="map_catalog_assets",
                record_type="asset",
                action="asset_attached",
                payload=payload,
                query=f"""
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
                params=(
                    dataset_id,
                    asset_id,
                    payload["role"],
                    payload["asset_uri"],
                    _json_adapter(payload),
                ),
            )

    def load_assets(self, dataset_id: str) -> list[dict[str, Any]]:
        """Load asset metadata for one dataset."""

        return _load_related(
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
            return self._save_related_record(
                cursor,
                dataset_id=dataset_id,
                record_id=product_name,
                table="map_catalog_products",
                record_type="product",
                action="asset_processed",
                payload=payload,
                query=f"""
                    insert into {self.schema}.map_catalog_products (
                        dataset_id, product_name, asset_uri, record, created_at, updated_at
                    )
                    values (%s, %s, %s, %s, now(), now())
                    on conflict (dataset_id, product_name) do update set
                        asset_uri = excluded.asset_uri,
                        record = excluded.record,
                        updated_at = now()
                    """,
                params=(
                    dataset_id,
                    product_name,
                    payload.get("asset_uri"),
                    _json_adapter(payload),
                ),
            )

    def load_products(self, dataset_id: str) -> list[dict[str, Any]]:
        """Load processed products for one dataset."""

        return _load_related(
            self.connection,
            self.schema,
            "map_catalog_products",
            dataset_id,
        )

    def save_boundary(self, boundary: Mapping[str, Any]) -> str:
        """Upsert a vineyard boundary geometry and append an audit entry."""

        return _upsert_boundary(self.connection, self.schema, boundary)

    def save_sensor(self, sensor: Mapping[str, Any]) -> str:
        """Upsert a sensor point location and append an audit entry."""

        return _upsert_sensor(self.connection, self.schema, sensor)

    def save_stac_collections(self, collections: Sequence[Mapping[str, Any]]) -> list[str]:
        """Upsert STAC collections through pgSTAC and audit each collection write."""

        return _upsert_stac_collections(self.connection, self.schema, list(collections))

    def save_stac_item(self, item: Mapping[str, Any]) -> str:
        """Upsert a STAC item through pgSTAC and append a matching audit entry."""

        return _upsert_stac_item(self.connection, self.schema, item)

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
            _write_audit(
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
            _write_audit(
                cursor,
                self.schema,
                record_type,
                record_id,
                action,
                dict(new_state),
                previous_state,
                created_at=created_at,
            )

    def _save_related_record(
        self,
        cursor: Any,
        *,
        dataset_id: str,
        record_id: str,
        table: str,
        record_type: str,
        action: str,
        payload: Mapping[str, Any],
        query: str,
        params: tuple[Any, ...],
    ) -> str:
        """Upsert an asset/product row and append the matching audit record."""

        previous = _previous_record(cursor, self.schema, table, dataset_id, record_id)
        cursor.execute(query, params)
        _write_audit(
            cursor,
            self.schema,
            record_type,
            f"{dataset_id}/{record_id}",
            action,
            dict(payload),
            previous,
        )
        return f"postgresql://{self.schema}.{table}/{dataset_id}/{record_id}"


__all__ = ["LiveCatalogStore"]
