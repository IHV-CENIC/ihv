"""Own audited asset and processed-product mutations for the live map catalog."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Mapping

from ingestion.catalog.live_catalog_audit import write_audit as _write_audit
from ingestion.catalog.live_catalog_record_queries import previous_record as _previous_record
from ingestion.contracts.related_record_contracts import (
    RelatedRecordKind,
    related_record_spec,
)
from common.postgres.json_adapter import json_adapter as _json_adapter


_ASSET_UPSERT_QUERY = """
                    insert into {schema}.{table} (
                        dataset_id, asset_id, role, asset_uri, record, created_at, updated_at
                    )
                    values (%s, %s, %s, %s, %s, now(), now())
                    on conflict (dataset_id, asset_id) do update set
                        role = excluded.role,
                        asset_uri = excluded.asset_uri,
                        record = excluded.record,
                        updated_at = now()
                    """

_PRODUCT_UPSERT_QUERY = """
                    insert into {schema}.{table} (
                        dataset_id, product_name, asset_uri, record, created_at, updated_at
                    )
                    values (%s, %s, %s, %s, now(), now())
                    on conflict (dataset_id, product_name) do update set
                        asset_uri = excluded.asset_uri,
                        record = excluded.record,
                        updated_at = now()
                    """


@dataclass(frozen=True)
class _LiveRelatedRecordWriteSpec:
    """Describe one kind-specific live related-record upsert.

    Attributes:
        query_template: Parameterized SQL with trusted schema and table placeholders.
        params_builder: Adapter from dataset, record identity, and payload to driver
            parameters.
    """

    query_template: str
    params_builder: Callable[[str, str, Mapping[str, Any]], tuple[Any, ...]]


_LIVE_RELATED_RECORD_WRITE_SPECS: dict[RelatedRecordKind, _LiveRelatedRecordWriteSpec] = {
    "asset": _LiveRelatedRecordWriteSpec(
        query_template=_ASSET_UPSERT_QUERY,
        params_builder=lambda dataset_id, record_id, payload: (
            dataset_id,
            record_id,
            payload["role"],
            payload["asset_uri"],
            _json_adapter(payload),
        ),
    ),
    "product": _LiveRelatedRecordWriteSpec(
        query_template=_PRODUCT_UPSERT_QUERY,
        params_builder=lambda dataset_id, record_id, payload: (
            dataset_id,
            record_id,
            payload.get("asset_uri"),
            _json_adapter(payload),
        ),
    ),
}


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
        write_spec = _LIVE_RELATED_RECORD_WRITE_SPECS[kind]
        payload = dict(record)
        record_id = str(payload[spec.identifier_field])
        with self.connection, self.connection.cursor() as cursor:
            previous = _previous_record(
                cursor,
                self.schema,
                spec.table_name,
                ("dataset_id", spec.identifier_field),
                (dataset_id, record_id),
            )
            cursor.execute(
                write_spec.query_template.format(
                    schema=self.schema,
                    table=spec.table_name,
                ),
                write_spec.params_builder(dataset_id, record_id, payload),
            )
            _write_audit(
                cursor,
                self.schema,
                spec.kind,
                f"{dataset_id}/{record_id}",
                spec.audit_action,
                dict(payload),
                previous,
            )
        return f"postgresql://{self.schema}.{spec.table_name}/{dataset_id}/{record_id}"


__all__ = ["LiveRelatedRecordWriter"]
