"""Own Field Capture's canonical PostGIS ownership predicate.

The capture-record, media-record, Scout-record, and media-job owners share these contracts
without importing one another. Direct persistence owners select the trusted session or event
record kind here so private authorization cannot drift between independent queries.
"""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID


_OwnedRecordKind = Literal["event", "session"]
_OWNED_RECORD_COLUMNS: dict[_OwnedRecordKind, tuple[str, str]] = {
    "event": ("field_capture_events", "event_id"),
    "session": ("field_capture_sessions", "session_id"),
}


class FieldCaptureNotFoundError(LookupError):
    """Signal that the authenticated caller cannot access the requested persistence record."""


class FieldCaptureRevisionConflictError(ValueError):
    """Signal that a record changed since the client loaded it or cannot be restored."""


def require_owned_record(
    connection: Any,
    schema: str,
    record_id: UUID,
    owner_id: str,
    *,
    kind: _OwnedRecordKind,
) -> None:
    """Require that one Field Capture record belongs to the authenticated owner.

    Args:
        connection: Open psycopg2-compatible connection for the authorization query.
        schema: Trusted PostGIS schema that contains Field Capture tables.
        record_id: Session or event identifier to authorize.
        owner_id: Better Auth subject expected to own the record.
        kind: Trusted record kind selecting the table and identifier column.

    Raises:
        FieldCaptureNotFoundError: If the record is absent or owned by another subject.
    """
    table_name, id_column = _OWNED_RECORD_COLUMNS[kind]
    live_event_clause = " and deleted_at is null" if kind == "event" else ""
    with connection, connection.cursor() as cursor:
        cursor.execute(
            f"select 1 from {schema}.{table_name} where {id_column} = %s and owner_id = %s"
            f"{live_event_clause}",
            (record_id, owner_id),
        )
        if cursor.fetchone() is None:
            raise FieldCaptureNotFoundError(str(record_id))


__all__ = [
    "FieldCaptureNotFoundError",
    "FieldCaptureRevisionConflictError",
    "require_owned_record",
]
