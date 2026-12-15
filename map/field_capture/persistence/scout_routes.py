"""Persist private and public Field Capture Scout route-window reads.

Private reads authorize the requested session against the verified owner. Public reads derive
the session, owner, and observation window only from an explicitly public Scout event before
querying its route points.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from map.field_capture.persistence.ownership import (
    FieldCaptureNotFoundError,
    require_owned_record,
)


@dataclass(frozen=True)
class ScoutRouteRepository:
    """Read authorized Scout route windows through one live PostGIS connection.

    Attributes:
        connection: Open psycopg2-compatible connection for the current operation.
        schema: Trusted Field Capture PostGIS schema name.
    """

    connection: Any
    schema: str

    def list_public_track_points(
        self, event_id: UUID, window_minutes: int = 15
    ) -> list[dict[str, object]]:
        """Return route context only for the public observation that owns the time window.

        Args:
            event_id: Public Scout event around which route context is requested.
            window_minutes: Inclusive route window before and after the observation time.

        Returns:
            Ordered WGS84 route points, or an empty list for an event without a session.

        Raises:
            FieldCaptureNotFoundError: If the event is absent or is not public.
        """

        with self.connection, self.connection.cursor() as cursor:
            cursor.execute(
                f"""
                select session_id, owner_id, observed_at
                from {self.schema}.field_capture_events
                where event_id = %s and visibility = 'public' and deleted_at is null
                """,
                (event_id,),
            )
            row = cursor.fetchone()
        if row is None:
            raise FieldCaptureNotFoundError(str(event_id))
        if row[0] is None:
            return []
        return self._list_track_points(
            UUID(str(row[0])), str(row[1]), row[2], window_minutes=window_minutes
        )

    def list_track_points(
        self,
        session_id: UUID,
        owner_id: str,
        observed_at: datetime,
        window_minutes: int = 15,
    ) -> list[dict[str, object]]:
        """Return an owned session's ordered route context around one Scout observation.

        Args:
            session_id: Session that owns the route points.
            owner_id: Verified Better Auth subject that scopes the session lookup.
            observed_at: Observation time at the center of the route window.
            window_minutes: Inclusive route window before and after ``observed_at``.

        Returns:
            Ordered WGS84 route points inside the requested time window.

        Raises:
            FieldCaptureNotFoundError: If the session is absent or belongs to another owner.
        """

        require_owned_record(
            self.connection,
            self.schema,
            session_id,
            owner_id,
            kind="session",
        )
        return self._list_track_points(session_id, owner_id, observed_at, window_minutes)

    def _list_track_points(
        self,
        session_id: UUID,
        owner_id: str,
        observed_at: datetime,
        window_minutes: int,
    ) -> list[dict[str, object]]:
        """Read one authorized session's ordered route points without repeating its guard.

        Args:
            session_id: Session that owns the route points.
            owner_id: Event/session owner selected by an already-authorized caller.
            observed_at: Observation time at the center of the route window.
            window_minutes: Inclusive route window before and after ``observed_at``.

        Returns:
            Ordered WGS84 route points inside the requested time window.
        """

        delta = timedelta(minutes=window_minutes)
        with self.connection, self.connection.cursor() as cursor:
            cursor.execute(
                f"""
                select observed_at, st_x(geom), st_y(geom), accuracy_meters
                from {self.schema}.field_capture_track_points
                where session_id = %s and owner_id = %s
                  and observed_at between %s and %s
                order by observed_at
                """,
                (session_id, owner_id, observed_at - delta, observed_at + delta),
            )
            rows = cursor.fetchall()
        return [
            {
                "observed_at": row[0].isoformat(),
                "longitude": float(row[1]),
                "latitude": float(row[2]),
                "accuracy_meters": float(row[3]) if row[3] is not None else None,
            }
            for row in rows
        ]


__all__ = ["ScoutRouteRepository"]
