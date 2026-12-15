"""Persist owner-scoped Field Capture sessions, track points, and events.

The reconnect-aware aggregate repository binds this owner to a live PostGIS connection for
each API operation. Media metadata, Scout reads, and background queue transitions remain in
their focused persistence owners.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Mapping
from uuid import UUID, uuid4

from map.field_capture.persistence.ownership import require_owned_record
from common.postgres.json_adapter import json_adapter


@dataclass(frozen=True)
class CaptureRecordRepository:
    """Write private capture records through one live PostGIS connection.

    Attributes:
        connection: Open psycopg2-compatible connection for the current operation.
        schema: Trusted Field Capture PostGIS schema name.
    """

    connection: Any
    schema: str

    def create_session(
        self, owner_id: str, started_at: datetime, metadata: Mapping[str, object]
    ) -> UUID:
        """Create one active capture session owned by the verified Better Auth subject.

        Args:
            owner_id: Authenticated Better Auth subject that owns the session.
            started_at: Client-supplied session start time.
            metadata: Validated session metadata persisted with the record.

        Returns:
            Newly generated capture-session identifier.
        """

        session_id = uuid4()
        record = {
            "session_id": str(session_id),
            "owner_id": owner_id,
            "metadata": dict(metadata),
        }
        with self.connection, self.connection.cursor() as cursor:
            cursor.execute(
                f"""
                insert into {self.schema}.field_capture_sessions
                    (session_id, owner_id, status, started_at, record)
                values (%s, %s, 'active', %s, %s)
                """,
                (session_id, owner_id, started_at, json_adapter(record)),
            )
        return session_id

    def add_track_point(
        self, session_id: UUID, owner_id: str, point: Mapping[str, object]
    ) -> UUID:
        """Append a GPS point only when the session belongs to the requester.

        Args:
            session_id: Capture session that owns the point.
            owner_id: Authenticated Better Auth subject allowed to append to the session.
            point: Validated observation, accuracy, optional motion data, and WGS84
                coordinates.

        Returns:
            Newly generated track-point identifier.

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
        point_id = uuid4()
        with self.connection, self.connection.cursor() as cursor:
            cursor.execute(
                f"""
                insert into {self.schema}.field_capture_track_points (
                    track_point_id, session_id, owner_id, observed_at, accuracy_meters,
                    altitude_meters, heading_degrees, speed_mps, record, geom
                ) values (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    ST_SetSRID(ST_MakePoint(%s, %s), 4326)
                )
                """,
                (
                    point_id,
                    session_id,
                    owner_id,
                    point["observed_at"],
                    point.get("accuracy_meters"),
                    point.get("altitude_meters"),
                    point.get("heading_degrees"),
                    point.get("speed_mps"),
                    json_adapter(dict(point)),
                    point["longitude"],
                    point["latitude"],
                ),
            )
        return point_id

    def create_event(self, owner_id: str, event: Mapping[str, object]) -> UUID:
        """Persist a private-by-default note or Scout observation point.

        Args:
            owner_id: Authenticated Better Auth subject that owns the event.
            event: Validated event values, including optional capture session and WGS84 point.

        Returns:
            Newly generated event identifier.

        Raises:
            FieldCaptureNotFoundError: If the optional parent session belongs to another owner.
        """

        session_value = event.get("session_id")
        session_id = UUID(str(session_value)) if session_value is not None else None
        if session_id is not None:
            require_owned_record(
                self.connection,
                self.schema,
                session_id,
                owner_id,
                kind="session",
            )
        event_id = uuid4()
        record = dict(event) | {"event_id": str(event_id), "owner_id": owner_id}
        with self.connection, self.connection.cursor() as cursor:
            cursor.execute(
                f"""
                insert into {self.schema}.field_capture_events (
                    event_id, session_id, owner_id, event_type, severity, visibility,
                    observed_at, text, record, geom
                ) values (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    ST_SetSRID(ST_MakePoint(%s, %s), 4326)
                )
                """,
                (
                    event_id,
                    session_id,
                    owner_id,
                    event["event_type"],
                    event["severity"],
                    event["visibility"],
                    event["observed_at"],
                    event["text"],
                    json_adapter(record),
                    event["longitude"],
                    event["latitude"],
                ),
            )
        return event_id


__all__ = ["CaptureRecordRepository"]
