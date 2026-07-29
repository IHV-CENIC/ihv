"""Register Field Capture versioned HTTP routes on the FastAPI application.

Application configuration, dependency construction, authentication, and lifecycle ownership
remain in :mod:`map.field_capture.api`. This module owns request adaptation at the HTTP
boundary: it translates validated request models and verified identities into direct repository
or media service calls without introducing an aggregate service facade.
"""

from __future__ import annotations

from datetime import datetime
from typing import Callable
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, status

from map.field_capture.auth import BetterAuthIdentity
from map.field_capture.contracts import (
    CompleteUploadRequest,
    PresignUploadRequest,
    ScoutEventCreateRequest,
    ScoutEventVisibilityUpdateRequest,
    SessionCreateRequest,
    TrackPointCreateRequest,
)
from map.field_capture.media_service import FieldCaptureMediaService
from map.field_capture.persistence import FieldCaptureNotFoundError
from map.field_capture.repository import FieldCaptureRepository
from map.field_capture.storage import UploadValidationError

_IdentityDependency = Callable[..., BetterAuthIdentity]


def register_session_event_routes(
    app: FastAPI,
    *,
    repository: FieldCaptureRepository,
    current_identity: _IdentityDependency,
) -> None:
    """Register authenticated session, track-point, event, and visibility writes.

    Args:
        app: FastAPI application that receives the route bindings.
        repository: Connection-owning persistence composition root.
        current_identity: FastAPI dependency that verifies the caller's bearer token.
    """

    @app.post("/v1/sessions", status_code=status.HTTP_201_CREATED)
    def create_session(
        request: SessionCreateRequest,
        identity: BetterAuthIdentity = Depends(current_identity),
    ) -> dict[str, str]:
        """Create one private Field Capture session for the authenticated subject."""

        session_id = repository.capture_records.create_session(
            identity.user_id, request.started_at, request.metadata
        )
        return {"session_id": str(session_id)}

    @app.post("/v1/sessions/{session_id}/track-points", status_code=status.HTTP_201_CREATED)
    def add_track_point(
        session_id: UUID,
        request: TrackPointCreateRequest,
        identity: BetterAuthIdentity = Depends(current_identity),
    ) -> dict[str, str]:
        """Append one validated GPS observation to the caller's owned session."""

        try:
            point_id = repository.capture_records.add_track_point(
                session_id,
                identity.user_id,
                request.model_dump(mode="json"),
            )
        except FieldCaptureNotFoundError as exc:
            raise _not_found() from exc
        return {"track_point_id": str(point_id)}

    @app.post("/v1/events", status_code=status.HTTP_201_CREATED)
    def create_event(
        request: ScoutEventCreateRequest,
        identity: BetterAuthIdentity = Depends(current_identity),
    ) -> dict[str, str]:
        """Persist a private-by-default note or Scout event for the authenticated subject."""

        try:
            event_id = repository.capture_records.create_event(
                identity.user_id, request.model_dump(mode="json")
            )
        except FieldCaptureNotFoundError as exc:
            raise _not_found() from exc
        return {"event_id": str(event_id)}

    @app.patch("/v1/events/{event_id}/visibility")
    def update_event_visibility(
        event_id: UUID,
        request: ScoutEventVisibilityUpdateRequest,
        identity: BetterAuthIdentity = Depends(current_identity),
    ) -> dict[str, str]:
        """Change public visibility only when the event belongs to the caller."""

        try:
            visibility = repository.scout_records.set_event_visibility(
                event_id, identity.user_id, request.visibility
            )
        except FieldCaptureNotFoundError as exc:
            raise _not_found() from exc
        return {"visibility": visibility}


def register_public_scout_routes(
    app: FastAPI,
    *,
    repository: FieldCaptureRepository,
    media_service: FieldCaptureMediaService,
) -> None:
    """Register visibility-gated public Scout query, route, and media endpoints.

    Args:
        app: FastAPI application that receives the route bindings.
        repository: Persistence root exposing the public Scout read owner.
        media_service: Cross-boundary workflow owner for authorized media playback.
    """

    @app.get("/v1/public/scout/events")
    def list_public_scout_events(
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        event_type: str | None = None,
        severity: str | None = None,
        source: str | None = None,
        user: str | None = None,
    ) -> dict[str, object]:
        """List only explicitly public Scout entries for the public map layer."""

        return {
            "events": [
                event.to_api_record()
                for event in repository.scout_records.list_public_scout_events(
                    date_from=date_from,
                    date_to=date_to,
                    event_type=event_type,
                    severity=severity,
                    source=source,
                    user=user,
                )
            ]
        }

    @app.get("/v1/public/scout/events/{event_id}/route")
    def list_public_scout_route(event_id: UUID) -> dict[str, object]:
        """Return the selected public event's bounded route context."""

        try:
            points = repository.scout_records.list_public_track_points(event_id)
        except FieldCaptureNotFoundError as exc:
            raise _not_found() from exc
        return {"track_points": points}

    @app.get("/v1/public/scout/media/{media_id}/download")
    def download_public_scout_media(media_id: UUID) -> dict[str, str]:
        """Issue one short-lived playback URL for media attached to a public entry."""

        try:
            url = media_service.presign_public_media_download(media_id)
        except FieldCaptureNotFoundError as exc:
            raise _not_found() from exc
        except UploadValidationError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        return {"download_url": url}


def register_private_scout_routes(
    app: FastAPI,
    *,
    repository: FieldCaptureRepository,
    current_identity: _IdentityDependency,
) -> None:
    """Register authenticated Scout collection and route-context reads.

    Args:
        app: FastAPI application that receives the route bindings.
        repository: Persistence root exposing the owner-scoped Scout read owner.
        current_identity: FastAPI dependency that verifies the caller's bearer token.
    """

    @app.get("/v1/scout/events")
    def list_scout_events(
        identity: BetterAuthIdentity = Depends(current_identity),
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        event_type: str | None = None,
        severity: str | None = None,
        source: str | None = None,
        user: str | None = None,
    ) -> dict[str, object]:
        """List only the signed-in user's Scout records and media metadata."""

        if user is not None and user != identity.user_id:
            raise _not_found()
        return {
            "events": [
                event.to_api_record()
                for event in repository.scout_records.list_scout_events(
                    identity.user_id,
                    date_from=date_from,
                    date_to=date_to,
                    event_type=event_type,
                    severity=severity,
                    source=source,
                )
            ]
        }

    @app.get("/v1/sessions/{session_id}/track-points")
    def list_track_points(
        session_id: UUID,
        observed_at: datetime,
        identity: BetterAuthIdentity = Depends(current_identity),
    ) -> dict[str, object]:
        """Return route context without exposing another user's private observation."""

        try:
            points = repository.scout_records.list_track_points(
                session_id, identity.user_id, observed_at
            )
        except FieldCaptureNotFoundError as exc:
            raise _not_found() from exc
        return {"track_points": points}


def register_media_routes(
    app: FastAPI,
    *,
    media_service: FieldCaptureMediaService,
    current_identity: _IdentityDependency,
) -> None:
    """Register authenticated media presign, completion, and playback routes.

    Args:
        app: FastAPI application that receives the route bindings.
        media_service: Cross-boundary upload, queue, and playback workflow owner.
        current_identity: FastAPI dependency that verifies the caller's bearer token.
    """

    @app.post("/v1/media/presign", status_code=status.HTTP_201_CREATED)
    def presign_media(
        request: PresignUploadRequest,
        identity: BetterAuthIdentity = Depends(current_identity),
    ) -> dict[str, object]:
        """Persist an upload intent and issue its server-owned S3 PUT contract."""

        try:
            media_id, upload = media_service.presign_upload(identity.user_id, request)
        except FieldCaptureNotFoundError as exc:
            raise _not_found() from exc
        except UploadValidationError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
            ) from exc
        return {
            "media_id": str(media_id),
            "upload_url": upload.url,
            "bucket": upload.bucket,
            "object_key": upload.object_key,
            "expires_in_seconds": upload.expires_in_seconds,
        }

    @app.post("/v1/media/{media_id}/complete", status_code=status.HTTP_202_ACCEPTED)
    def complete_media(
        media_id: UUID,
        request: CompleteUploadRequest,
        identity: BetterAuthIdentity = Depends(current_identity),
    ) -> dict[str, str]:
        """Verify one uploaded object and enqueue its durable post-processing job."""

        try:
            job_id = media_service.complete_upload(media_id, identity.user_id, request)
        except FieldCaptureNotFoundError as exc:
            raise _not_found() from exc
        except UploadValidationError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        return {"media_job_id": str(job_id), "status": "queued"}

    @app.get("/v1/media/{media_id}/download")
    def download_media(
        media_id: UUID,
        identity: BetterAuthIdentity = Depends(current_identity),
    ) -> dict[str, str]:
        """Issue one authenticated user's short-lived media playback URL."""

        try:
            url = media_service.presign_media_download(media_id, identity.user_id)
        except FieldCaptureNotFoundError as exc:
            raise _not_found() from exc
        except UploadValidationError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        return {"download_url": url}


def _not_found() -> HTTPException:
    """Return the Field Capture API's non-enumerating record response."""

    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND, detail="field-capture record not found"
    )


__all__ = [
    "register_media_routes",
    "register_private_scout_routes",
    "register_public_scout_routes",
    "register_session_event_routes",
]
