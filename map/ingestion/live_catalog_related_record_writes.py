"""Own audited asset and processed-product mutations for the live map catalog."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from map.ingestion.live_catalog_audit import write_audit as _write_audit
from map.ingestion.live_catalog_record_queries import previous_record as _previous_record
from map.ingestion.related_record_contracts import (
    RelatedRecordKind,
    RelatedRecordSpec,
    related_record_spec,
)
from map.postgres_json import json_adapter as _json_adapter


@dataclass(frozen=True)
class LiveRelatedRecordWriter:
    """Persist audited related catalog records through PostGIS.

    Attributes:
        connection: Open psycopg2-compatible connection.
        schema: Trusted live catalog schema name.
    """

    connection: Any
    schema: str

    def save(
        self,
        dataset_id: str,
        record: Mapping[str, Any],
        *,
        kind: RelatedRecordKind,
    ) -> str:
        """Upsert one related record and its kind-specific audit row.

        Args:
            dataset_id: Dataset that owns the related record.
            record: Related-record payload containing its kind-specific identifier.
            kind: Asset or processed-product category to persist.

        Returns:
            Stable Postgres-style related-record URI.
        """

        spec = related_record_spec(kind)
        if kind == "asset":
            return _save_live_asset(self.connection, self.schema, dataset_id, record, spec)
        return _save_live_product(self.connection, self.schema, dataset_id, record, spec)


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
    spec: RelatedRecordSpec,
) -> str:
    """Upsert asset metadata for a dataset and append its audit entry.

    Args:
        connection: Open Postgres connection that owns the transaction.
        schema: Schema containing the live catalog tables.
        dataset_id: Dataset that owns the asset.
        asset: Asset payload with ``asset_id``, ``role``, and ``asset_uri``.
        spec: Shared asset storage and audit identity.

    Returns:
        Stable Postgres-style URI for the persisted asset record.
    """

    payload = dict(asset)
    asset_id = str(payload[spec.identifier_field])
    with connection, connection.cursor() as cursor:
        return _save_live_related_record(
            cursor,
            schema=schema,
            write=_LiveRelatedRecordWrite(
                dataset_id=dataset_id,
                record_id=asset_id,
                record_id_column=spec.identifier_field,
                table=spec.table_name,
                record_type=spec.kind,
                action=spec.audit_action,
                payload=payload,
                query=f"""
                    insert into {schema}.{spec.table_name} (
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
    spec: RelatedRecordSpec,
) -> str:
    """Upsert processed-product metadata and append its audit entry.

    Args:
        connection: Open Postgres connection that owns the transaction.
        schema: Schema containing the live catalog tables.
        dataset_id: Dataset that owns the processed product.
        product: Product payload with ``product_name`` and an optional ``asset_uri``.
        spec: Shared processed-product storage and audit identity.

    Returns:
        Stable Postgres-style URI for the persisted product record.
    """

    payload = dict(product)
    product_name = str(payload[spec.identifier_field])
    with connection, connection.cursor() as cursor:
        return _save_live_related_record(
            cursor,
            schema=schema,
            write=_LiveRelatedRecordWrite(
                dataset_id=dataset_id,
                record_id=product_name,
                record_id_column=spec.identifier_field,
                table=spec.table_name,
                record_type=spec.kind,
                action=spec.audit_action,
                payload=payload,
                query=f"""
                    insert into {schema}.{spec.table_name} (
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
