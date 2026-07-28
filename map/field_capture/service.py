"""Application orchestration for protected capture API operations."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from map.field_capture.contracts import (
    CompleteUploadRequest,
    PresignUploadRequest,
    ScoutEventCreateRequest,
    ScoutEventVisibilityUpdateRequest,
    SessionCreateRequest,
    TrackPointCreateRequest,
)
from map.field_capture.repository import FieldCaptureRepository
from map.field_capture.settings import FieldCaptureSettings
from map.field_capture.storage import (
    PresignedUpload,
    S3Presigner,
    UploadValidationError as _UploadValidationError,
)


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
        """Verify the uploaded object and queue post-upload media/STT processing.

        The queue transition is performed by the connection-bound media-job owner; the
        aggregate repository remains responsible only for media ownership and storage lookup.
        """

        media = self.repository.media_storage(media_id, owner_id)
        if not self.presigner.object_matches_expected_size(
            str(media["bucket"]), str(media["object_key"]), int(media["content_length"])
        ):
            raise _UploadValidationError(
                "uploaded object is missing or has an unexpected size"
            )
        return self.repository.media_jobs.queue_media_processing(
            media_id, owner_id, request.sha256, self.settings.stt
        )

    def list_scout_events(
        self,
        owner_id: str,
        *,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        event_type: str | None = None,
        severity: str | None = None,
        source: str | None = None,
    ) -> list[dict[str, object]]:
        """Return one user's filtered scout records without a cross-account query path."""

        return [
            event.to_api_record()
            for event in self.repository.scout_records.list_scout_events(
                owner_id,
                date_from=date_from,
                date_to=date_to,
                event_type=event_type,
                severity=severity,
                source=source,
            )
        ]

    def list_track_points(
        self,
        session_id: UUID,
        owner_id: str,
        observed_at: datetime,
    ) -> list[dict[str, object]]:
        """Return the route context for one owner-scoped observation session."""

        return self.repository.scout_records.list_track_points(
            session_id, owner_id, observed_at
        )

    def list_public_scout_events(
        self,
        *,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        event_type: str | None = None,
        severity: str | None = None,
        source: str | None = None,
        user: str | None = None,
    ) -> list[dict[str, object]]:
        """Return only events that an owner explicitly marked public."""

        return [
            event.to_api_record()
            for event in self.repository.scout_records.list_public_scout_events(
                date_from=date_from,
                date_to=date_to,
                event_type=event_type,
                severity=severity,
                source=source,
                user=user,
            )
        ]

    def set_event_visibility(
        self, event_id: UUID, owner_id: str, request: ScoutEventVisibilityUpdateRequest
    ) -> str:
        """Update an owned event's explicit public/private setting."""

        return self.repository.scout_records.set_event_visibility(
            event_id, owner_id, request.visibility
        )

    def list_public_track_points(self, event_id: UUID) -> list[dict[str, object]]:
        """Return route context only when the selected event is publicly visible."""

        return self.repository.scout_records.list_public_track_points(event_id)

    def presign_media_download(self, media_id: UUID, owner_id: str) -> str:
        """Return an expiring playback URL only for the authenticated media owner."""

        media = self.repository.media_storage(media_id, owner_id)
        if media["processing_status"] == "awaiting_upload":
            raise _UploadValidationError("media upload is not complete")
        return self.presigner.create_download(str(media["bucket"]), str(media["object_key"]))

    def presign_public_media_download(self, media_id: UUID) -> str:
        """Issue an expiring URL only for media attached to a public scout event."""

        media = self.repository.scout_records.public_media_storage(media_id)
        if media["processing_status"] == "awaiting_upload":
            raise _UploadValidationError("media upload is not complete")
        return self.presigner.create_download(str(media["bucket"]), str(media["object_key"]))


__all__ = ["FieldCaptureService"]
