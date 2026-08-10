"""Persist related asset and product records for the live map catalog.

``LiveRelatedRecordCatalog`` implements the shared component contract. This module owns its
PostGIS upserts, related-record reads, and matching audit entries.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from map.ingestion.live_catalog_audit import write_audit as _write_audit
from map.ingestion.live_catalog_record_queries import (
    load_related_records as _load_related_records,
    previous_record as _previous_record,
)
from map.ingestion.live_catalog_sql_params import json_adapter as _json_adapter


@dataclass(frozen=True)
class LiveRelatedRecordCatalog:
    """Persist and load live asset and processed-product records.

    Attributes:
        connection: Open psycopg2-compatible connection.
        schema: Trusted live catalog schema name.
    """

    connection: Any
    schema: str

    def save_asset(self, dataset_id: str, asset: Mapping[str, Any]) -> str:
        """Upsert one dataset asset and its audit record.

        Args:
            dataset_id: Dataset that owns the asset.
            asset: Asset payload containing its stable identifier and URI.

        Returns:
            Stable Postgres-style asset URI.
        """

        return save_live_asset(self.connection, self.schema, dataset_id, asset)

    def load_assets(self, dataset_id: str) -> list[dict[str, Any]]:
        """Load every asset associated with one dataset.

        Args:
            dataset_id: Dataset whose assets should be loaded.

        Returns:
            Asset payloads in stable database order.
        """

        return load_live_assets(self.connection, self.schema, dataset_id)

    def save_product(self, dataset_id: str, product: Mapping[str, Any]) -> str:
        """Upsert one processed product and its audit record.

        Args:
            dataset_id: Dataset that owns the product.
            product: Product payload containing its stable name and URI.

        Returns:
            Stable Postgres-style product URI.
        """

        return save_live_product(self.connection, self.schema, dataset_id, product)

    def load_products(self, dataset_id: str) -> list[dict[str, Any]]:
        """Load every processed product associated with one dataset.

        Args:
            dataset_id: Dataset whose products should be loaded.

        Returns:
            Product payloads in stable database order.
        """

        return load_live_products(self.connection, self.schema, dataset_id)


@dataclass(frozen=True)
class _LiveRelatedRecordWrite:
    """Bundle persistence and audit details for one related catalog record.

    Attributes:
        dataset_id: Dataset that owns the related record.
        record_id: Stable asset or product identity.
        record_id_column: Trusted table column containing ``record_id``.
        table: Trusted related-record table name.
        record_type: Logical audit record category.
        action: Audit action for the write.
        payload: New JSON-compatible record state.
        query: Parameterized upsert SQL.
        params: Driver parameters for ``query``.
    """

    dataset_id: str
    record_id: str
    record_id_column: str
    table: str
    record_type: str
    action: str
    payload: Mapping[str, Any]
    query: str
    params: tuple[Any, ...]


def save_live_asset(
    connection: Any,
    schema: str,
    dataset_id: str,
    asset: Mapping[str, Any],
) -> str:
    """Upsert asset metadata for a dataset and append its audit entry.

    Args:
        connection: Open Postgres connection that owns the transaction.
        schema: Schema containing the live catalog tables.
        dataset_id: Dataset that owns the asset.
        asset: Asset payload with ``asset_id``, ``role``, and ``asset_uri``.

    Returns:
        Stable Postgres-style URI for the persisted asset record.
    """

    payload = dict(asset)
    asset_id = str(payload["asset_id"])
    with connection, connection.cursor() as cursor:
        return _save_live_related_record(
            cursor,
            schema=schema,
            write=_LiveRelatedRecordWrite(
                dataset_id=dataset_id,
                record_id=asset_id,
                record_id_column="asset_id",
                table="map_catalog_assets",
                record_type="asset",
                action="asset_attached",
                payload=payload,
                query=f"""
                    insert into {schema}.map_catalog_assets (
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
            ),
        )


def load_live_assets(
    connection: Any,
    schema: str,
    dataset_id: str,
) -> list[dict[str, Any]]:
    """Load asset metadata for one dataset from the live catalog.

    Args:
        connection: Open Postgres connection used for the lookup.
        schema: Schema containing the live catalog tables.
        dataset_id: Dataset whose attached assets should be read.

    Returns:
        Asset records in the stable order used by the shared SQL reader.
    """

    return _load_related_records(connection, schema, "map_catalog_assets", dataset_id)


def save_live_product(
    connection: Any,
    schema: str,
    dataset_id: str,
    product: Mapping[str, Any],
) -> str:
    """Upsert processed-product metadata for a dataset and append its audit entry.

    Args:
        connection: Open Postgres connection that owns the transaction.
        schema: Schema containing the live catalog tables.
        dataset_id: Dataset that owns the processed product.
        product: Product payload with ``product_name`` and an optional ``asset_uri``.

    Returns:
        Stable Postgres-style URI for the persisted product record.
    """

    payload = dict(product)
    product_name = str(payload["product_name"])
    with connection, connection.cursor() as cursor:
        return _save_live_related_record(
            cursor,
            schema=schema,
            write=_LiveRelatedRecordWrite(
                dataset_id=dataset_id,
                record_id=product_name,
                record_id_column="product_name",
                table="map_catalog_products",
                record_type="product",
                action="asset_processed",
                payload=payload,
                query=f"""
                    insert into {schema}.map_catalog_products (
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
            ),
        )


def load_live_products(
    connection: Any,
    schema: str,
    dataset_id: str,
) -> list[dict[str, Any]]:
    """Load processed-product metadata for one dataset from the live catalog.

    Args:
        connection: Open Postgres connection used for the lookup.
        schema: Schema containing the live catalog tables.
        dataset_id: Dataset whose processed products should be read.

    Returns:
        Product records in the stable order used by the shared SQL reader.
    """

    return _load_related_records(connection, schema, "map_catalog_products", dataset_id)


def _save_live_related_record(
    cursor: Any,
    *,
    schema: str,
    write: _LiveRelatedRecordWrite,
) -> str:
    """Write one related record and its previous-state-aware catalog audit row.

    Args:
        cursor: Open database cursor participating in the caller's transaction.
        schema: Trusted live catalog schema name.
        write: Complete related-record persistence request.

    Returns:
        Stable Postgres-style related-record URI.
    """

    previous = _previous_record(
        cursor,
        schema,
        write.table,
        ("dataset_id", write.record_id_column),
        (write.dataset_id, write.record_id),
    )
    cursor.execute(write.query, write.params)
    _write_audit(
        cursor,
        schema,
        write.record_type,
        f"{write.dataset_id}/{write.record_id}",
        write.action,
        dict(write.payload),
        previous,
    )
    return f"postgresql://{schema}.{write.table}/{write.dataset_id}/{write.record_id}"


__all__ = [
    "LiveRelatedRecordCatalog",
    "load_live_assets",
    "load_live_products",
    "save_live_asset",
    "save_live_product",
]
