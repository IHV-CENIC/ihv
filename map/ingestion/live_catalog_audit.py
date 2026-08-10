"""Persist previous-state-aware audit events for the live map catalog.

Dataset, related-record, spatial, GIS-reference, and STAC owners call this module directly
after their database writes. The connection-bound component adapts that same SQL contract to
the catalog-store interface.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from map.ingestion.catalog_audit import catalog_change_source as _catalog_change_source
from map.ingestion.live_catalog_sql_params import json_adapter as _json_adapter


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
    """Append one source-attributed live catalog audit row.

    Args:
        cursor: Open database cursor participating in the caller's transaction.
        schema: Trusted live catalog schema name.
        record_type: Logical catalog record category.
        record_id: Stable identity within the category.
        action: Mutation action recorded for the change.
        new_state: JSON-compatible state after the mutation.
        previous_state: Optional state replaced by the mutation.
        created_at: Optional explicit event timestamp.
    """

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


__all__ = ["LiveCatalogAudit", "write_audit"]
