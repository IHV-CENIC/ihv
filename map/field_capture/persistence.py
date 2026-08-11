"""Share Field Capture's PostGIS ownership predicates.

The capture-record, media-record, Scout-record, and media-job owners share these contracts
without importing one another. Direct persistence owners use the explicit session and event
predicates here so private authorization cannot drift between independent queries.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID


class FieldCaptureNotFoundError(LookupError):
    """Signal that the authenticated caller cannot access the requested persistence record."""


def require_owned_session(
    connection: Any,
    schema: str,
    session_id: UUID,
    owner_id: str,
) -> None:
    """Require that a Field Capture session belongs to the authenticated owner.

    Args:
        connection: Open psycopg2-compatible connection for the authorization query.
        schema: Trusted PostGIS schema that contains Field Capture tables.
        session_id: Session identifier to authorize.
        owner_id: Better Auth subject expected to own the session.

    Raises:
        FieldCaptureNotFoundError: If the session is absent or owned by another subject.
    """
    with connection, connection.cursor() as cursor:
        cursor.execute(
            f"select 1 from {schema}.field_capture_sessions "
            "where session_id = %s and owner_id = %s",
            (session_id, owner_id),
        )
        if cursor.fetchone() is None:
            raise FieldCaptureNotFoundError(str(session_id))


def require_owned_event(
    connection: Any,
    schema: str,
    event_id: UUID,
    owner_id: str,
) -> None:
    """Require that a Field Capture event belongs to the authenticated owner.

    Args:
        connection: Open psycopg2-compatible connection for the authorization query.
        schema: Trusted PostGIS schema that contains Field Capture tables.
        event_id: Event identifier to authorize.
        owner_id: Better Auth subject expected to own the event.

    Raises:
        FieldCaptureNotFoundError: If the event is absent or owned by another subject.
    """
    with connection, connection.cursor() as cursor:
        cursor.execute(
            f"select 1 from {schema}.field_capture_events "
            "where event_id = %s and owner_id = %s",
            (event_id, owner_id),
        )
        if cursor.fetchone() is None:
            raise FieldCaptureNotFoundError(str(event_id))


__all__ = [
    "FieldCaptureNotFoundError",
    "require_owned_event",
    "require_owned_session",
]
