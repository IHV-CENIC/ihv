"""FastAPI application for the Better Auth-protected field-capture service."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware

from map.field_capture.auth import (
    AuthenticationError,
    BetterAuthIdentity,
    BetterAuthTokenVerifier,
)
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
from map.field_capture.settings import FieldCaptureSettings
from map.field_capture.storage import S3Presigner, UploadValidationError


def create_app() -> FastAPI:
    """Create the fail-closed protected field-capture API.

    Returns:
        Configured FastAPI application with direct persistence routes and media orchestration.
    """

    settings = FieldCaptureSettings.from_env()
    repository = FieldCaptureRepository.from_settings(settings.postgres)
    media_service = FieldCaptureMediaService(settings, repository, S3Presigner(settings.s3))
    verifier = BetterAuthTokenVerifier(settings.better_auth)
    app = FastAPI(
        title="IHV field-capture API",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    if settings.allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.allowed_origins),
            allow_credentials=False,
            allow_methods=["GET", "POST", "PATCH"],
            allow_headers=["Authorization", "Content-Type"],
        )

    @app.on_event("shutdown")
    def close_repository() -> None:
        """Close the process-owned PostGIS connection during application shutdown."""

        repository.close()

    def current_identity(
        authorization: Annotated[str | None, Header()] = None,
    ) -> BetterAuthIdentity:
        """Verify the configured Better Auth bearer contract for one protected request."""

        try:
            return verifier.verify_header(authorization)
        except AuthenticationError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="valid Better Auth bearer token required",
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc

    @app.get("/healthz", include_in_schema=False)
    def healthz() -> dict[str, str]:
        """Expose only configuration-complete process health to Kubernetes probes."""

        return {"status": "ok"}

    @app.post("/v1/sessions", status_code=status.HTTP_201_CREATED)
    def create_session(
        request: SessionCreateRequest,
        identity: BetterAuthIdentity = Depends(current_identity),
    ) -> dict[str, str]:
        """Create one private Field Capture session for the authenticated subject."""

        session_id = repository.create_session(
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
            point_id = repository.add_track_point(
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
            event_id = repository.create_event(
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

    @app.get("/v1/public/scout/events")
    def list_public_scout_events(
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        event_type: str | None = None,
        severity: str | None = None,
        source: str | None = None,
        user: str | None = None,
    ) -> dict[str, object]:
        """List only explicitly public scout entries for the public map layer."""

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

    return app


def _not_found() -> HTTPException:
    """Return the Field Capture API's non-enumerating record response."""

    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND, detail="field-capture record not found"
    )
