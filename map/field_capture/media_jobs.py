"""Persist and atomically lease Field Capture background media-processing jobs.

This owner contains only queue state transitions. The aggregate Field Capture repository
supplies a live connection, while the capture-record and media-record owners retain their
write and parent-authorization boundaries.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid4

from map.field_capture.persistence import FieldCaptureNotFoundError
from map.field_capture.settings import SttSettings
from map.postgres_json import json_adapter


@dataclass(frozen=True)
class MediaProcessingJob:
    """Represent one atomically claimed private media record for the background worker.

    Attributes:
        job_id: Durable media-job identifier in the Field Capture queue.
        media_id: Private media record claimed by this job.
        bucket: S3-compatible bucket holding the uploaded object.
        object_key: Private storage key read by the worker.
        media_kind: Declared photo or audio type used to select processing.
        content_type: Declared upload MIME type.
        content_length: Declared object size used for worker validation.
    """

    job_id: UUID
    media_id: UUID
    bucket: str
    object_key: str
    media_kind: str
    content_type: str
    content_length: int


@dataclass(frozen=True)
class MediaJobRepository:
    """Operate on Field Capture's media-job tables through one live PostGIS connection.

    A caller constructs this value for one operation, so the aggregate repository can provide a
    reconnect-aware connection without leaking its unrelated persistence responsibilities.

    Attributes:
        connection: Open psycopg2-compatible connection for the current operation.
        schema: Trusted Field Capture PostGIS schema name.
    """

    connection: Any
    schema: str

    def queue_media_processing(
        self,
        media_id: UUID,
        owner_id: str,
        sha256: str | None,
        stt: SttSettings,
    ) -> UUID:
        """Atomically queue durable media/STT work without persisting the STT API key.

        Args:
            media_id: Uploaded media record to transition from ``awaiting_upload``.
            owner_id: Authenticated owner that scopes the transition.
            sha256: Optional client-supplied integrity hash retained with the media record.
            stt: Runtime STT endpoint and model settings; its API key is never persisted.

        Returns:
            Newly created durable media-job identifier.

        Raises:
            FieldCaptureNotFoundError: If the owned media is missing or not awaiting upload.
        """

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
        """Claim one queued job while safely allowing future worker replicas to contend.

        Returns:
            The claimed media job, or ``None`` when the queue has no available work.
        """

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
        """Persist a transcript, or finalize non-audio media, for a claimed running job.

        Args:
            job_id: Currently running job to mark successful.
            transcript: Optional transcribed text retained on the associated media record.

        Raises:
            FieldCaptureNotFoundError: If the job is absent or no longer running.
        """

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
        """Make a failed job explicit without storing unbounded remote-service output.

        Args:
            job_id: Currently running job to mark failed.
            reason: Failure detail, truncated to the durable diagnostic limit.
        """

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
        """Recover jobs left running by a terminated scale-to-zero worker Pod.

        Args:
            lease_seconds: Maximum allowed running-job age before requeueing it.

        Returns:
            Number of abandoned jobs returned to the queue.
        """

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


__all__ = ["MediaJobRepository", "MediaProcessingJob"]
