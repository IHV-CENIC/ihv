"""Persist Field Capture media identity, parent ownership, and playback authorization.

This owner contains the PostGIS side of media presigning and playback. Cross-system S3 and
queue coordination remains in ``media_service``, while queue state transitions remain in
``media_jobs``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from map.field_capture.persistence.ownership import (
    FieldCaptureNotFoundError,
    require_owned_record,
)
from common.postgres.json_adapter import json_adapter


@dataclass(frozen=True)
class MediaRecordRepository:
    """Authorize private and deliberately public media reads through PostGIS.

    Attributes:
        connection: Open psycopg2-compatible connection for the current operation.
        schema: Trusted Field Capture PostGIS schema name.
    """

    connection: Any
    schema: str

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
        """Record an authorized upload before issuing its server-owned presigned URL.

        Args:
            media_id: Server-generated media identifier.
            owner_id: Authenticated Better Auth subject that owns the upload.
            session_id: Optional owned session parent.
            event_id: Optional owned event parent.
            bucket: Server-selected S3-compatible bucket.
            object_key: Server-generated private storage key.
            media_kind: Validated photo, audio, or video category.
            content_type: Validated upload MIME type.
            content_length: Declared upload size in bytes.
            filename: Sanitized display filename retained in the record.

        Raises:
            FieldCaptureNotFoundError: If an optional parent is absent or belongs to another
                owner.
        """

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
        """Return one owned media object's storage identity and declared size.

        Args:
            media_id: Private media record to load.
            owner_id: Authenticated Better Auth subject expected to own the record.

        Returns:
            Bucket, object key, declared size, processing status, and content type.

        Raises:
            FieldCaptureNotFoundError: If the media is absent or belongs to another owner.
        """

        return self._media_storage_from_query(
            media_id,
            f"""
                select bucket, object_key, content_length, processing_status, content_type
                from {self.schema}.field_capture_media
                where media_id = %s and owner_id = %s
            """,
            (media_id, owner_id),
        )

    def public_media_storage(self, media_id: UUID) -> dict[str, object]:
        """Return storage details only when media belongs to a public Scout event.

        Args:
            media_id: Requested media identifier.

        Returns:
            Private storage identity and media state for a deliberately public attachment.

        Raises:
            FieldCaptureNotFoundError: If the media is absent or its event is not public.
        """

        return self._media_storage_from_query(
            media_id,
            f"""
                select media.bucket, media.object_key, media.content_length,
                       media.processing_status, media.content_type
                from {self.schema}.field_capture_media as media
                join {self.schema}.field_capture_events as event
                  on event.event_id = media.event_id
                where media.media_id = %s and event.visibility = 'public'
                  and event.deleted_at is null
            """,
            (media_id,),
        )

    def _media_storage_from_query(
        self,
        media_id: UUID,
        query: str,
        parameters: tuple[object, ...],
    ) -> dict[str, object]:
        """Load and normalize storage fields after a caller fixes the access predicate.

        Private-owner and public-event methods supply trusted SQL containing their mandatory
        authorization condition. This shared path owns only execution, not-found behavior, and
        database-value projection.

        Args:
            media_id: Requested media identifier used for a stable not-found diagnostic.
            query: Repository-owned SQL with an explicit owner or public-visibility predicate.
            parameters: DB-API parameters aligned with ``query``.

        Returns:
            Bucket, object key, declared size, processing status, and content type.

        Raises:
            FieldCaptureNotFoundError: If the access-scoped query returns no media record.
        """

        with self.connection, self.connection.cursor() as cursor:
            cursor.execute(query, parameters)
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
            require_owned_record(
                self.connection,
                self.schema,
                session_id,
                owner_id,
                kind="session",
            )
        if event_id is not None:
            require_owned_record(
                self.connection,
                self.schema,
                event_id,
                owner_id,
                kind="event",
            )


__all__ = ["MediaRecordRepository"]
