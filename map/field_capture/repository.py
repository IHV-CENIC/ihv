"""Persist field-capture records and enforce PostGIS-backed ownership boundaries.

The repository owns API and worker database access.  Its Scout-query helpers deliberately keep
their shared optional filters separate from the access predicates selected by the public entry
points, so a future query cannot accidentally broaden read visibility.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
import json
from threading import Lock
from typing import Any, Callable, Mapping
from uuid import UUID, uuid4

from map.field_capture.schema import initialize_field_capture_schema
from map.field_capture.settings import PostgresSettings, SttSettings


class FieldCaptureNotFoundError(LookupError):
    """Raised when an authenticated user does not own a requested capture record."""


@dataclass(frozen=True)
class MediaProcessingJob:
    """One atomically claimed private media record for the background worker."""

    job_id: UUID
    media_id: UUID
    bucket: str
    object_key: str
    media_kind: str
    content_type: str
    content_length: int


@dataclass(frozen=True)
class ScoutEvent:
    """One owner-visible or deliberately public scout record without storage identities."""

    event_id: UUID
    session_id: UUID | None
    owner_id: str
    event_type: str
    severity: str
    visibility: str
    observed_at: datetime
    text: str
    longitude: float
    latitude: float
    source: str | None
    media: list[dict[str, object]]

    def to_api_record(self) -> dict[str, object]:
        """Serialize display-safe records without leaking an S3 object key."""

        return {
            "event_id": str(self.event_id),
            "session_id": str(self.session_id) if self.session_id else None,
            "owner_id": self.owner_id,
            "event_type": self.event_type,
            "severity": self.severity,
            "visibility": self.visibility,
            "observed_at": self.observed_at.isoformat(),
            "text": self.text,
            "longitude": self.longitude,
            "latitude": self.latitude,
            "source": self.source,
            "media": self.media,
        }


@dataclass
class FieldCaptureRepository:
    """Use dedicated PostGIS tables without widening public catalog table contracts."""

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
                (session_id, owner_id, started_at, json_adapter(record)),
            )
        return session_id

    def add_track_point(
        self, session_id: UUID, owner_id: str, point: Mapping[str, object]
    ) -> UUID:
        """Append a GPS point only when the session belongs to the requester."""

        self._require_owned_session(session_id, owner_id)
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
        """Persist a private-by-default note or scout observation point."""

        session_value = event.get("session_id")
        session_id = UUID(str(session_value)) if session_value is not None else None
        if session_id is not None:
            self._require_owned_session(session_id, owner_id)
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
                    json_adapter(record),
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
            raise FieldCaptureNotFoundError(str(media_id))
        return {
            "bucket": str(row[0]),
            "object_key": str(row[1]),
            "content_length": int(row[2]),
            "processing_status": str(row[3]),
            "content_type": str(row[4]),
        }

    def list_scout_events(
        self,
        owner_id: str,
        *,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        event_type: str | None = None,
        severity: str | None = None,
        source: str | None = None,
    ) -> list[ScoutEvent]:
        """List one owner's Scout records with display-safe media metadata.

        Args:
            owner_id: Verified Better Auth subject that scopes every returned event.
            date_from: Optional inclusive lower observation-time bound.
            date_to: Optional inclusive upper observation-time bound.
            event_type: Optional exact event-type filter.
            severity: Optional exact severity filter.
            source: Optional exact ``record.metadata.source`` filter.

        Returns:
            At most 250 newest records owned by ``owner_id``.  Media records omit their bucket
            and object key.
        """

        conditions = ["event.owner_id = %s"]
        parameters: list[object] = [owner_id]
        filter_conditions, filter_parameters = _scout_event_filter_terms(
            date_from=date_from,
            date_to=date_to,
            event_type=event_type,
            severity=severity,
            source=source,
        )
        conditions.extend(filter_conditions)
        parameters.extend(filter_parameters)
        return self._list_scout_events(conditions, parameters)

    def list_public_scout_events(
        self,
        *,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        event_type: str | None = None,
        severity: str | None = None,
        source: str | None = None,
        user: str | None = None,
    ) -> list[ScoutEvent]:
        """List explicitly public Scout events without allowing private rows into the query.

        Args:
            date_from: Optional inclusive lower observation-time bound.
            date_to: Optional inclusive upper observation-time bound.
            event_type: Optional exact event-type filter.
            severity: Optional exact severity filter.
            source: Optional exact ``record.metadata.source`` filter.
            user: Optional exact event-owner filter for public sharing views.

        Returns:
            At most 250 newest public records with display-safe media metadata.
        """

        conditions = ["event.visibility = 'public'"]
        parameters: list[object] = []
        filter_conditions, filter_parameters = _scout_event_filter_terms(
            date_from=date_from,
            date_to=date_to,
            event_type=event_type,
            severity=severity,
            source=source,
        )
        conditions.extend(filter_conditions)
        parameters.extend(filter_parameters)
        if user is not None:
            conditions.append("event.owner_id = %s")
            parameters.append(user)
        return self._list_scout_events(conditions, parameters)

    def set_event_visibility(self, event_id: UUID, owner_id: str, visibility: str) -> str:
        """Let only an event owner make the event and its attached media publicly readable."""

        with self.connection, self.connection.cursor() as cursor:
            cursor.execute(
                f"""
                update {self.schema}.field_capture_events
                set visibility = %s, updated_at = now()
                where event_id = %s and owner_id = %s
                returning visibility
                """,
                (visibility, event_id, owner_id),
            )
            row = cursor.fetchone()
        if row is None:
            raise FieldCaptureNotFoundError(str(event_id))
        return str(row[0])

    def public_media_storage(self, media_id: UUID) -> dict[str, object]:
        """Return storage details only when the media belongs to a public event."""

        with self.connection, self.connection.cursor() as cursor:
            cursor.execute(
                f"""
                select media.bucket, media.object_key, media.content_length,
                       media.processing_status, media.content_type
                from {self.schema}.field_capture_media as media
                join {self.schema}.field_capture_events as event
                  on event.event_id = media.event_id
                where media.media_id = %s and event.visibility = 'public'
                """,
                (media_id,),
            )
            row = cursor.fetchone()
        if row is None:
            raise FieldCaptureNotFoundError(str(media_id))
        return {
            "bucket": str(row[0]),
            "object_key": str(row[1]),
            "content_length": int(row[2]),
            "processing_status": str(row[3]),
            "content_type": str(row[4]),
        }

    def list_public_track_points(
        self, event_id: UUID, window_minutes: int = 15
    ) -> list[dict[str, object]]:
        """Return route context only for the public observation that owns the time window."""

        with self.connection, self.connection.cursor() as cursor:
            cursor.execute(
                f"""
                select session_id, owner_id, observed_at
                from {self.schema}.field_capture_events
                where event_id = %s and visibility = 'public'
                """,
                (event_id,),
            )
            row = cursor.fetchone()
        if row is None:
            raise FieldCaptureNotFoundError(str(event_id))
        if row[0] is None:
            return []
        return self.list_track_points(
            UUID(str(row[0])), str(row[1]), row[2], window_minutes=window_minutes
        )

    def _list_scout_events(
        self, conditions: list[str], parameters: list[object]
    ) -> list[ScoutEvent]:
        """Run a display-safe record query after its caller sets the visibility scope."""

        where_clause = " and ".join(conditions)
        with self.connection, self.connection.cursor() as cursor:
            cursor.execute(
                f"""
                select event.event_id, event.session_id, event.owner_id, event.event_type,
                       event.severity, event.visibility, event.observed_at, event.text,
                       st_x(event.geom), st_y(event.geom),
                       nullif(event.record #>> '{{metadata,source}}', ''),
                       coalesce(media.items, '[]'::json)
                from {self.schema}.field_capture_events as event
                left join lateral (
                    select json_agg(
                        json_build_object(
                            'media_id', media.media_id,
                            'media_kind', media.media_kind,
                            'content_type', media.content_type,
                            'processing_status', media.processing_status,
                            'transcript', media.transcript,
                            'filename', media.record ->> 'filename'
                        ) order by media.created_at
                    ) as items
                    from {self.schema}.field_capture_media as media
                    where media.event_id = event.event_id and media.owner_id = event.owner_id
                ) as media on true
                where {where_clause}
                order by event.observed_at desc
                limit 250
                """,
                parameters,
            )
            rows = cursor.fetchall()
        return [
            ScoutEvent(
                event_id=UUID(str(row[0])),
                session_id=UUID(str(row[1])) if row[1] is not None else None,
                owner_id=str(row[2]),
                event_type=str(row[3]),
                severity=str(row[4]),
                visibility=str(row[5]),
                observed_at=row[6],
                text=str(row[7]),
                longitude=float(row[8]),
                latitude=float(row[9]),
                source=str(row[10]) if row[10] is not None else None,
                media=_media_records(row[11]),
            )
            for row in rows
        ]

    def list_track_points(
        self,
        session_id: UUID,
        owner_id: str,
        observed_at: datetime,
        window_minutes: int = 15,
    ) -> list[dict[str, object]]:
        """Return an owned session's ordered route context around one scout observation."""

        self._require_owned_session(session_id, owner_id)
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

    def queue_media_processing(
        self, media_id: UUID, owner_id: str, sha256: str | None, stt: SttSettings
    ) -> UUID:
        """Atomically queue durable media/STT work without persisting the STT API key."""

        job_id = uuid4()
        with self.connection, self.connection.cursor() as cursor:
            cursor.execute(
                f"""
                update {self.schema}.field_capture_media
                set processing_status = 'processing_queued', sha256 = %s, updated_at = now()
                where media_id = %s and owner_id = %s and processing_status = 'awaiting_upload'
                """,
                (sha256, media_id, owner_id),
            )
            if cursor.rowcount != 1:
                raise FieldCaptureNotFoundError(str(media_id))
            cursor.execute(
                f"""
                insert into {self.schema}.field_capture_media_jobs
                    (media_job_id, media_id, job_type, status, record)
                values (%s, %s, 'process_media', 'queued', %s)
                """,
                (
                    job_id,
                    media_id,
                    json_adapter(
                        {
                            "stt_endpoint": stt.url,
                            "stt_model": stt.model,
                            "api_key_persisted": False,
                        }
                    ),
                ),
            )
        return job_id

    def claim_next_media_job(self) -> MediaProcessingJob | None:
        """Claim exactly one queued job, safely allowing future worker replicas to contend."""

        with self.connection, self.connection.cursor() as cursor:
            cursor.execute(
                f"""
                with next_job as (
                    select media_job_id
                    from {self.schema}.field_capture_media_jobs
                    where status = 'queued'
                    order by created_at
                    for update skip locked
                    limit 1
                ), claimed as (
                    update {self.schema}.field_capture_media_jobs as job
                    set status = 'running', attempts = attempts + 1,
                        started_at = now(), last_error = null
                    from next_job
                    where job.media_job_id = next_job.media_job_id
                    returning job.media_job_id, job.media_id
                )
                select claimed.media_job_id, media.media_id, media.bucket, media.object_key,
                       media.media_kind, media.content_type, media.content_length
                from claimed
                join {self.schema}.field_capture_media as media
                  on media.media_id = claimed.media_id
                """
            )
            row = cursor.fetchone()
        if row is None:
            return None
        return MediaProcessingJob(
            job_id=UUID(str(row[0])),
            media_id=UUID(str(row[1])),
            bucket=str(row[2]),
            object_key=str(row[3]),
            media_kind=str(row[4]),
            content_type=str(row[5]),
            content_length=int(row[6]),
        )

    def complete_media_job(self, job_id: UUID, transcript: str | None = None) -> None:
        """Persist a transcript, or finalize non-audio media, for a claimed running job."""

        with self.connection, self.connection.cursor() as cursor:
            cursor.execute(
                f"""
                update {self.schema}.field_capture_media as media
                set processing_status = 'processed',
                    transcript = coalesce(%s, media.transcript),
                    updated_at = now()
                from {self.schema}.field_capture_media_jobs as job
                where job.media_job_id = %s and job.media_id = media.media_id
                  and job.status = 'running'
                """,
                (transcript, job_id),
            )
            if cursor.rowcount != 1:
                raise FieldCaptureNotFoundError(str(job_id))
            cursor.execute(
                f"""
                update {self.schema}.field_capture_media_jobs
                set status = 'succeeded', completed_at = now()
                where media_job_id = %s and status = 'running'
                """,
                (job_id,),
            )

    def fail_media_job(self, job_id: UUID, reason: str) -> None:
        """Make a failed job explicit without storing unbounded remote-service output."""

        safe_reason = reason.strip()[:500] or "media processing failed"
        with self.connection, self.connection.cursor() as cursor:
            cursor.execute(
                f"""
                update {self.schema}.field_capture_media as media
                set processing_status = 'failed', updated_at = now()
                from {self.schema}.field_capture_media_jobs as job
                where job.media_job_id = %s and job.media_id = media.media_id
                  and job.status = 'running'
                """,
                (job_id,),
            )
            cursor.execute(
                f"""
                update {self.schema}.field_capture_media_jobs
                set status = 'failed', last_error = %s, completed_at = now()
                where media_job_id = %s and status = 'running'
                """,
                (safe_reason, job_id),
            )

    def requeue_stale_media_jobs(self, lease_seconds: int) -> int:
        """Recover jobs left running by a terminated scale-to-zero worker pod."""

        with self.connection, self.connection.cursor() as cursor:
            cursor.execute(
                f"""
                update {self.schema}.field_capture_media_jobs
                set status = 'queued', started_at = null,
                    last_error = 'worker lease expired; requeued'
                where status = 'running'
                  and started_at < now() - (%s * interval '1 second')
                """,
                (lease_seconds,),
            )
            return int(cursor.rowcount)

    def require_owned_media_parent(
        self, owner_id: str, session_id: UUID | None, event_id: UUID | None
    ) -> None:
        """Confirm that every upload parent belongs to the authenticated user."""

        self._require_owned_parent(owner_id, session_id, event_id)

    def _require_owned_session(self, session_id: UUID, owner_id: str) -> None:
        with self.connection, self.connection.cursor() as cursor:
            cursor.execute(
                f"select 1 from {self.schema}.field_capture_sessions "
                "where session_id = %s and owner_id = %s",
                (session_id, owner_id),
            )
            if cursor.fetchone() is None:
                raise FieldCaptureNotFoundError(str(session_id))

    def _require_owned_parent(
        self, owner_id: str, session_id: UUID | None, event_id: UUID | None
    ) -> None:
        if session_id is not None:
            self._require_owned_session(session_id, owner_id)
        if event_id is not None:
            with self.connection, self.connection.cursor() as cursor:
                cursor.execute(
                    f"select 1 from {self.schema}.field_capture_events "
                    "where event_id = %s and owner_id = %s",
                    (event_id, owner_id),
                )
                if cursor.fetchone() is None:
                    raise FieldCaptureNotFoundError(str(event_id))


def json_adapter(value: object) -> object:
    """Wrap a JSON value for the repository's required psycopg2 connection."""

    from psycopg2.extras import Json

    return Json(value)


def _media_records(value: object) -> list[dict[str, object]]:
    """Normalize psycopg's JSON return shape without widening repository callers."""

    decoded = json.loads(value) if isinstance(value, str) else value
    return [dict(item) for item in decoded] if isinstance(decoded, list) else []


def _scout_event_filter_terms(
    *,
    date_from: datetime | None,
    date_to: datetime | None,
    event_type: str | None,
    severity: str | None,
    source: str | None,
) -> tuple[list[str], list[object]]:
    """Build shared parameterized optional filters for either Scout visibility scope.

    This helper deliberately does not choose an owner or visibility predicate.  The private and
    public repository methods add those access-control conditions before using these terms.

    Args:
        date_from: Optional inclusive lower observation-time bound.
        date_to: Optional inclusive upper observation-time bound.
        event_type: Optional exact event-type filter.
        severity: Optional exact severity filter.
        source: Optional exact ``record.metadata.source`` filter.

    Returns:
        SQL condition fragments and same-order DB-API parameters for the supplied filters.
    """

    conditions: list[str] = []
    parameters: list[object] = []
    if date_from is not None:
        conditions.append("event.observed_at >= %s")
        parameters.append(date_from)
    if date_to is not None:
        conditions.append("event.observed_at <= %s")
        parameters.append(date_to)
    if event_type is not None:
        conditions.append("event.event_type = %s")
        parameters.append(event_type)
    if severity is not None:
        conditions.append("event.severity = %s")
        parameters.append(severity)
    if source is not None:
        conditions.append("coalesce(event.record #>> '{metadata,source}', '') = %s")
        parameters.append(source)
    return conditions, parameters
