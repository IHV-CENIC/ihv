"""Own audited asset and processed-product mutations for the live map catalog."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from map.ingestion.live_catalog_audit import write_audit as _write_audit
from map.ingestion.live_catalog_record_queries import previous_record as _previous_record
from map.ingestion.live_catalog_sql_params import json_adapter as _json_adapter


@dataclass(frozen=True)
class LiveRelatedRecordWriter:
    """Persist audited related catalog records through PostGIS.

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

        return _save_live_asset(self.connection, self.schema, dataset_id, asset)

    def save_product(self, dataset_id: str, product: Mapping[str, Any]) -> str:
        """Upsert one processed product and its audit record.

        Args:
            dataset_id: Dataset that owns the product.
            product: Product payload containing its stable name and URI.

        Returns:
            Stable Postgres-style product URI.
        """

        return _save_live_product(self.connection, self.schema, dataset_id, product)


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


def _save_live_asset(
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


def _save_live_product(
    connection: Any,
    schema: str,
    dataset_id: str,
    product: Mapping[str, Any],
) -> str:
    """Upsert processed-product metadata and append its audit entry.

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


def _save_live_related_record(
    cursor: Any,
    *,
    schema: str,
    write: _LiveRelatedRecordWrite,
) -> str:
    """Write one related record and its previous-state-aware audit row.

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


__all__ = ["LiveRelatedRecordWriter"]
