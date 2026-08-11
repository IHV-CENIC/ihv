"""Compose Field Capture's connection-aware persistence owners.

This aggregate owns reconnection and schema setup. It supplies the current live connection to
focused capture-record, media-record, media-job, Scout-event query, Scout-event visibility,
and Scout-route owners without re-exporting their persistence methods.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from threading import Lock
from typing import Any, Callable

from map.field_capture.capture_records import CaptureRecordRepository
from map.field_capture.media_jobs import MediaJobRepository
from map.field_capture.media_records import MediaRecordRepository
from map.field_capture.schema import initialize_field_capture_schema
from map.field_capture.scout_event_queries import ScoutEventQueryRepository
from map.field_capture.scout_event_visibility import ScoutEventVisibilityRepository
from map.field_capture.scout_routes import ScoutRouteRepository
from map.field_capture.settings import PostgresSettings


@dataclass
class FieldCaptureRepository:
    """Compose connection-bound Field Capture persistence owners.

    This aggregate owns reconnection and schema setup only. Callers obtain focused persistence
    owners through properties so each operation starts with the current live connection.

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
        """Open a reconnect-aware PostGIS composition root.

        Args:
            settings: Validated database connection settings.

        Returns:
            Repository that can rebind direct owners after a dropped connection.
        """

        return cls(
            cls._open_connection(settings),
            _reconnect=lambda: cls._open_connection(settings),
        )

    @staticmethod
    def _open_connection(settings: PostgresSettings) -> Any:
        """Open and UUID-enable one database connection from the owned settings.

        Args:
            settings: Validated database connection settings.

        Returns:
            Open psycopg2 connection with UUID adaptation registered.
        """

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
        """Return a live connection, recreating an API-owned one after a disconnect.

        Returns:
            Current open psycopg2-compatible connection.
        """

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
        """Return whether a psycopg2-compatible connection reports itself closed.

        Args:
            connection: Database connection or test double exposing an optional ``closed``
                value.

        Returns:
            ``True`` when the connection's closed state is truthy.
        """

        return bool(getattr(connection, "closed", False))

    def close(self) -> None:
        """Close the process-owned database connection when it is still open."""

        if not self._connection_is_closed(self._connection):
            self._connection.close()

    def initialize(self) -> None:
        """Apply the additive Field Capture schema before serving traffic."""

        with self.connection, self.connection.cursor() as cursor:
            initialize_field_capture_schema(cursor, self.schema)

    @property
    def capture_records(self) -> CaptureRecordRepository:
        """Bind the direct session, track-point, and event writer to the live connection.

        Returns:
            Capture-record owner for the caller's immediate operation.
        """

        return CaptureRecordRepository(connection=self.connection, schema=self.schema)

    @property
    def media_records(self) -> MediaRecordRepository:
        """Bind the direct private-media metadata owner to the live connection.

        Returns:
            Media-record owner for the caller's immediate operation.
        """

        return MediaRecordRepository(connection=self.connection, schema=self.schema)

    @property
    def media_jobs(self) -> MediaJobRepository:
        """Bind the direct media-job owner to this repository's current live connection.

        Returns:
            Queue-state owner for the caller's immediate operation. Re-access this property for
            a later operation so a reconnect is observed before constructing its owner.
        """

        return MediaJobRepository(connection=self.connection, schema=self.schema)

    @property
    def scout_event_queries(self) -> ScoutEventQueryRepository:
        """Bind private and public Scout event reads to the current connection.

        Returns:
            Scout-event query owner for the caller's immediate operation.
        """

        return ScoutEventQueryRepository(connection=self.connection, schema=self.schema)

    @property
    def scout_event_visibility(self) -> ScoutEventVisibilityRepository:
        """Bind owner-authorized Scout event visibility writes to the current connection.

        Returns:
            Scout-event visibility owner for the caller's immediate operation.
        """

        return ScoutEventVisibilityRepository(connection=self.connection, schema=self.schema)

    @property
    def scout_routes(self) -> ScoutRouteRepository:
        """Bind private and public Scout route reads to the current connection.

        Returns:
            Scout-route owner for the caller's immediate operation.
        """

        return ScoutRouteRepository(connection=self.connection, schema=self.schema)
