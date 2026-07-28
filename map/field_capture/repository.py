"""Compose Field Capture's connection-aware persistence owners.

This aggregate owns reconnection, session, event, and upload-parent workflows. It supplies the
live connection to focused Scout-record and media-job owners without re-exporting their state
transitions as aggregate methods.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from threading import Lock
from typing import Any, Callable, Mapping
from uuid import UUID, uuid4

from map.field_capture.media_jobs import MediaJobRepository
from map.field_capture.persistence import (
    FieldCaptureNotFoundError as _FieldCaptureNotFoundError,
)
from map.field_capture.persistence import json_adapter as _json_adapter
from map.field_capture.persistence import require_owned_event as _require_owned_event
from map.field_capture.persistence import require_owned_session as _require_owned_session
from map.field_capture.schema import initialize_field_capture_schema
from map.field_capture.scout_records import ScoutRecordRepository
from map.field_capture.settings import PostgresSettings


@dataclass
class FieldCaptureRepository:
    """Compose connection-bound Field Capture persistence owners.

    This aggregate owns reconnection, schema setup, sessions, events, and upload parents.
    Queue-state callers obtain :attr:`media_jobs` directly so queue transitions remain owned by
    :class:`map.field_capture.media_jobs.MediaJobRepository`.

    Attributes:
        _connection: Process-owned psycopg2 connection, possibly recreated after a disconnect.
        schema: Trusted PostGIS schema containing the Field Capture tables.
    """

    _connection: Any
    schema: str = "gis"
    _reconnect: Callable[[], Any] | None = field(default=None, repr=False)
    _reconnect_lock: Lock = field(default_factory=Lock, repr=False)

    @classmethod
    def from_settings(cls, settings: PostgresSettings) -> "FieldCaptureRepository":
        """Open a dedicated PostGIS connection for API or worker execution."""

        return cls(
            cls._open_connection(settings),
            _reconnect=lambda: cls._open_connection(settings),
        )

    @staticmethod
    def _open_connection(settings: PostgresSettings) -> Any:
        """Open and UUID-enable one database connection from the owned settings."""

        import psycopg2
        from psycopg2.extras import register_uuid

        connection = psycopg2.connect(
            host=settings.host,
            port=settings.port,
            dbname=settings.database,
            user=settings.user,
            password=settings.password,
        )
        register_uuid(conn_or_curs=connection)
        return connection

    @property
    def connection(self) -> Any:
        """Return a live connection, recreating an API-owned one after a disconnect."""

        if not self._connection_is_closed(self._connection):
            return self._connection
        if self._reconnect is None:
            return self._connection
        with self._reconnect_lock:
            if self._connection_is_closed(self._connection):
                self._connection = self._reconnect()
        return self._connection

    @staticmethod
    def _connection_is_closed(connection: Any) -> bool:
        """Support psycopg2's numeric state while keeping test doubles straightforward."""

        return bool(getattr(connection, "closed", False))

    def close(self) -> None:
        """Close the owned database connection."""

        if not self._connection_is_closed(self._connection):
            self._connection.close()

    def initialize(self) -> None:
        """Apply the additive field-capture schema before serving traffic."""

        with self.connection, self.connection.cursor() as cursor:
            initialize_field_capture_schema(cursor, self.schema)

    @property
    def media_jobs(self) -> MediaJobRepository:
        """Bind the direct media-job owner to this repository's current live connection.

        Returns:
            Queue-state owner for the caller's immediate operation. Re-access this property for
            a later operation so a reconnect is observed before constructing its owner.
        """

        return MediaJobRepository(connection=self.connection, schema=self.schema)

    @property
    def scout_records(self) -> ScoutRecordRepository:
        """Return the focused Scout persistence owner bound to this repository's connection.

        Returns:
            A Scout record owner that observes reconnects before every operation.
        """

        return ScoutRecordRepository(connection=self.connection, schema=self.schema)

    def create_session(
        self, owner_id: str, started_at: datetime, metadata: Mapping[str, object]
    ) -> UUID:
        """Create one active capture session owned by the verified Better Auth subject."""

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
                (session_id, owner_id, started_at, _json_adapter(record)),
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

        _require_owned_session(self.connection, self.schema, session_id, owner_id)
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
                    _json_adapter(dict(point)),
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
            _require_owned_session(self.connection, self.schema, session_id, owner_id)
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
                    _json_adapter(record),
                    event["longitude"],
                    event["latitude"],
                ),
            )
        return event_id

    def create_pending_media(
        self,
        *,
        media_id: UUID,
        owner_id: str,
        session_id: UUID | None,
        event_id: UUID | None,
        bucket: str,
        object_key: str,
        media_kind: str,
        content_type: str,
        content_length: int,
        filename: str,
    ) -> None:
        """Record an upload before issuing its server-owned presigned URL."""

        self.require_owned_media_parent(owner_id, session_id, event_id)
        record = {"filename": filename, "media_id": str(media_id), "object_key": object_key}
        with self.connection, self.connection.cursor() as cursor:
            cursor.execute(
                f"""
                insert into {self.schema}.field_capture_media (
                    media_id, session_id, event_id, owner_id, bucket, object_key, media_kind,
                    content_type, content_length, processing_status, record
                ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'awaiting_upload', %s)
                """,
                (
                    media_id,
                    session_id,
                    event_id,
                    owner_id,
                    bucket,
                    object_key,
                    media_kind,
                    content_type,
                    content_length,
                    _json_adapter(record),
                ),
            )

    def media_storage(self, media_id: UUID, owner_id: str) -> dict[str, object]:
        """Return one owned media object's storage identity and declared size."""

        with self.connection, self.connection.cursor() as cursor:
            cursor.execute(
                f"""
                select bucket, object_key, content_length, processing_status, content_type
                from {self.schema}.field_capture_media
                where media_id = %s and owner_id = %s
                """,
                (media_id, owner_id),
            )
            row = cursor.fetchone()
        if row is None:
            raise _FieldCaptureNotFoundError(str(media_id))
        return {
            "bucket": str(row[0]),
            "object_key": str(row[1]),
            "content_length": int(row[2]),
            "processing_status": str(row[3]),
            "content_type": str(row[4]),
        }

    def require_owned_media_parent(
        self, owner_id: str, session_id: UUID | None, event_id: UUID | None
    ) -> None:
        """Confirm that every optional upload parent belongs to the authenticated user.

        Args:
            owner_id: Authenticated Better Auth subject expected to own each supplied parent.
            session_id: Optional capture-session parent for the media upload.
            event_id: Optional Scout-event parent for the media upload.

        Raises:
            FieldCaptureNotFoundError: If any supplied parent is absent or belongs to another
                owner.
        """

        if session_id is not None:
            _require_owned_session(self.connection, self.schema, session_id, owner_id)
        if event_id is not None:
            _require_owned_event(self.connection, self.schema, event_id, owner_id)
