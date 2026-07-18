"""Application orchestration for protected capture API operations."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID, uuid4

from map.field_capture.contracts import (
    CompleteUploadRequest,
    PresignUploadRequest,
    ScoutEventCreateRequest,
    SessionCreateRequest,
    TrackPointCreateRequest,
)
from map.field_capture.repository import FieldCaptureNotFoundError, FieldCaptureRepository
from map.field_capture.settings import FieldCaptureSettings
from map.field_capture.storage import PresignedUpload, S3Presigner, UploadValidationError


@dataclass
class FieldCaptureService:
    """Coordinate DB writes, S3 presigning, and durable asynchronous media jobs."""

    settings: FieldCaptureSettings
    repository: FieldCaptureRepository
    presigner: S3Presigner

    def create_session(self, owner_id: str, request: SessionCreateRequest) -> UUID:
        """Create a protected field session."""

        return self.repository.create_session(owner_id, request.started_at, request.metadata)

    def add_track_point(
        self, session_id: UUID, owner_id: str, request: TrackPointCreateRequest
    ) -> UUID:
        """Append an authenticated user's GPS point."""

        return self.repository.add_track_point(
            session_id, owner_id, request.model_dump(mode="json")
        )

    def create_event(self, owner_id: str, request: ScoutEventCreateRequest) -> UUID:
        """Create an authenticated user's field note or scout observation."""

        return self.repository.create_event(owner_id, request.model_dump(mode="json"))

    def presign_upload(
        self, owner_id: str, request: PresignUploadRequest
    ) -> tuple[UUID, PresignedUpload]:
        """Persist the upload intent and return an S3 PUT URL scoped to its owner."""

        media_id = uuid4()
        parent_id = request.event_id or request.session_id
        assert parent_id is not None
        self.repository.require_owned_media_parent(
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
        self.repository.create_pending_media(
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
        """Verify the uploaded object and queue post-upload media/STT processing."""

        media = self.repository.media_storage(media_id, owner_id)
        if not self.presigner.object_matches_expected_size(
            str(media["bucket"]), str(media["object_key"]), int(media["content_length"])
        ):
            raise UploadValidationError("uploaded object is missing or has an unexpected size")
        return self.repository.queue_media_processing(
            media_id, owner_id, request.sha256, self.settings.stt
        )


__all__ = [
    "FieldCaptureNotFoundError",
    "FieldCaptureService",
    "UploadValidationError",
]
