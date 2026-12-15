"""Persist owner-authorized Scout event visibility changes."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from map.field_capture.persistence.ownership import FieldCaptureNotFoundError


@dataclass(frozen=True)
class ScoutEventVisibilityRepository:
    """Update explicit Scout event sharing state through an owner-scoped predicate.

    Attributes:
        connection: Open psycopg2-compatible connection for the current operation.
        schema: Trusted Field Capture PostGIS schema name.
    """

    connection: Any
    schema: str

    def set_event_visibility(self, event_id: UUID, owner_id: str, visibility: str) -> str:
        """Change one owner's explicit public/private visibility setting.

        Args:
            event_id: Scout event to update.
            owner_id: Verified Better Auth subject allowed to update the event.
            visibility: Validated private or public sharing state.

        Returns:
            Persisted visibility value.

        Raises:
            FieldCaptureNotFoundError: If the event is missing or belongs to another owner.
        """

        with self.connection, self.connection.cursor() as cursor:
            cursor.execute(
                f"""
                update {self.schema}.field_capture_events
                set visibility = %s, updated_at = now()
                where event_id = %s and owner_id = %s and deleted_at is null
                returning visibility
                """,
                (visibility, event_id, owner_id),
            )
            row = cursor.fetchone()
        if row is None:
            raise FieldCaptureNotFoundError(str(event_id))
        return str(row[0])


__all__ = ["ScoutEventVisibilityRepository"]
