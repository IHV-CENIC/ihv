"""Coordinate protected Field Capture media storage and processing workflows."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from uuid import UUID, uuid4
from typing import Any, cast

from map.field_capture.contracts import (
    CompleteUploadRequest,
    PresignUploadRequest,
)
from map.field_capture.persistence.repository import FieldCaptureRepository
from map.field_capture.settings import FieldCaptureSettings
from map.field_capture.storage import (
    PresignedUpload,
    S3Presigner,
    UploadValidationError as _UploadValidationError,
)


@dataclass
class FieldCaptureMediaService:
    """Coordinate media metadata, S3 presigning, and asynchronous processing.

    Session, track, event, and Scout query operations remain with their persistence owners.
    This service exists only for workflows that cross the PostGIS, S3, and media-job
    boundaries.

    Attributes:
        settings: Fail-closed Field Capture runtime settings.
        repository: Reconnect-aware source of direct Field Capture persistence owners.
        presigner: Server-owned S3 upload and download URL issuer.
    """

    settings: FieldCaptureSettings
    repository: FieldCaptureRepository
    presigner: S3Presigner

    def presign_upload(
        self, owner_id: str, request: PresignUploadRequest
    ) -> tuple[UUID, PresignedUpload]:
        """Persist an owned upload intent and issue its server-scoped S3 PUT URL.

        Args:
            owner_id: Authenticated Better Auth subject that owns the upload.
            request: Validated media parent, filename, content type, kind, and byte length.

        Returns:
            New media identifier and the server-owned presigned upload contract.

        Raises:
            FieldCaptureNotFoundError: If the request names a parent not owned by the caller.
            UploadValidationError: If the requested media contract is unsafe to presign.
        """

        media_id = uuid4()
        parent_id = request.event_id or request.session_id
        assert parent_id is not None
        self.repository.media_records.require_owned_media_parent(
            owner_id, request.session_id, request.event_id
        )
        upload = self.presigner.create_upload(
            owner_id=owner_id,
            parent_id=parent_id,
            media_id=media_id,
            filename=request.filename,
            content_type=request.content_type,
            content_length=request.content_length,
        )
        self.repository.media_records.create_pending_media(
            media_id=media_id,
            owner_id=owner_id,
            session_id=request.session_id,
            event_id=request.event_id,
            bucket=upload.bucket,
            object_key=upload.object_key,
            media_kind=request.media_kind,
            content_type=request.content_type,
            content_length=request.content_length,
            filename=request.filename,
        )
        return media_id, upload

    def complete_upload(
        self, media_id: UUID, owner_id: str, request: CompleteUploadRequest
    ) -> UUID:
        """Verify the uploaded object and queue post-upload media/STT processing.

        Private media lookup and the queue transition are performed by their connection-bound
        direct owners.

        Args:
            media_id: Media identifier previously returned by :meth:`presign_upload`.
            owner_id: Authenticated Better Auth subject expected to own the media.
            request: Validated completion digest supplied after the S3 upload.

        Returns:
            Identifier of the durable media-processing job.

        Raises:
            FieldCaptureNotFoundError: If the media is absent or belongs to another owner.
            UploadValidationError: If the S3 object is absent or has an unexpected size.
        """

        media = self.repository.media_records.media_storage(media_id, owner_id)
        if not self.presigner.object_matches_expected_size(
            str(media["bucket"]),
            str(media["object_key"]),
            int(cast(Any, media["content_length"])),
        ):
            raise _UploadValidationError(
                "uploaded object is missing or has an unexpected size"
            )
        return self.repository.media_jobs.queue_media_processing(
            media_id, owner_id, request.sha256, self.settings.stt
        )

    def presign_media_download(self, media_id: UUID, owner_id: str) -> str:
        """Issue an expiring playback URL only for the authenticated media owner.

        Args:
            media_id: Requested media identifier.
            owner_id: Authenticated Better Auth subject expected to own the media.

        Returns:
            Short-lived server-issued S3 download URL.

        Raises:
            FieldCaptureNotFoundError: If the media is absent or belongs to another owner.
            UploadValidationError: If the upload has not been completed.
        """

        media = self.repository.media_records.media_storage(media_id, owner_id)
        return self._presign_completed_media_download(media)

    def presign_public_media_download(self, media_id: UUID) -> str:
        """Issue an expiring URL only for media attached to a public Scout event.

        Args:
            media_id: Requested public media identifier.

        Returns:
            Short-lived server-issued S3 download URL.

        Raises:
            FieldCaptureNotFoundError: If the media does not belong to a public Scout event.
            UploadValidationError: If the upload has not been completed.
        """

        media = self.repository.media_records.public_media_storage(media_id)
        return self._presign_completed_media_download(media)

    def _presign_completed_media_download(self, media: Mapping[str, object]) -> str:
        """Issue a playback URL after an access-scoped lookup confirms the media record.

        Args:
            media: Private-owner or public-event storage record returned by ``media_records``.

        Returns:
            Short-lived server-issued S3 download URL.

        Raises:
            UploadValidationError: If the upload has not been completed.
        """

        if media["processing_status"] == "awaiting_upload":
            raise _UploadValidationError("media upload is not complete")
        return self.presigner.create_download(str(media["bucket"]), str(media["object_key"]))


__all__ = ["FieldCaptureMediaService"]
