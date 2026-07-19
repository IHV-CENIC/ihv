"""PostGIS persistence for authenticated field-capture writes and job claiming."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Mapping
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


@dataclass
class FieldCaptureRepository:
    """Use dedicated PostGIS tables without widening public catalog table contracts."""

    connection: Any
    schema: str = "gis"

    @classmethod
    def from_settings(cls, settings: PostgresSettings) -> "FieldCaptureRepository":
        """Open a dedicated PostGIS connection for API or worker execution."""

        import psycopg2

        return cls(
            psycopg2.connect(
                host=settings.host,
                port=settings.port,
                dbname=settings.database,
                user=settings.user,
                password=settings.password,
            )
        )

    def close(self) -> None:
        """Close the owned database connection."""

        self.connection.close()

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
        """Persist a protected note or scout observation point."""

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
                    event_id, session_id, owner_id, event_type, severity, observed_at,
                    text, record, geom
                ) values (
                    %s, %s, %s, %s, %s, %s, %s, %s,
                    ST_SetSRID(ST_MakePoint(%s, %s), 4326)
                )
                """,
                (
                    event_id,
                    session_id,
                    owner_id,
                    event["event_type"],
                    event["severity"],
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

        with self.connection.cursor() as cursor:
            cursor.execute(
                f"""
                select bucket, object_key, content_length, processing_status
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
        }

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
        with self.connection.cursor() as cursor:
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
            with self.connection.cursor() as cursor:
                cursor.execute(
                    f"select 1 from {self.schema}.field_capture_events "
                    "where event_id = %s and owner_id = %s",
                    (event_id, owner_id),
                )
                if cursor.fetchone() is None:
                    raise FieldCaptureNotFoundError(str(event_id))


def json_adapter(value: object) -> object:
    """Adapt JSON values only when the live psycopg driver is available."""

    try:
        from psycopg2.extras import Json
    except ImportError:
        return value
    return Json(value)
