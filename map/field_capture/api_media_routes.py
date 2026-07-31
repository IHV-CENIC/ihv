"""Register public and authenticated Field Capture media workflow routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, status

from map.field_capture.api_http import IdentityDependency, not_found
from map.field_capture.auth import BetterAuthIdentity
from map.field_capture.contracts import CompleteUploadRequest, PresignUploadRequest
from map.field_capture.media_service import FieldCaptureMediaService
from map.field_capture.persistence import FieldCaptureNotFoundError
from map.field_capture.storage import UploadValidationError


def register_media_routes(
    app: FastAPI,
    *,
    media_service: FieldCaptureMediaService,
    current_identity: IdentityDependency,
) -> None:
    """Register public playback plus authenticated upload and playback routes.

    Args:
        app: FastAPI application that receives the route bindings.
        media_service: Cross-boundary upload, queue, and playback workflow owner.
        current_identity: Dependency that verifies the caller's bearer token.
    """

    @app.get("/v1/public/scout/media/{media_id}/download")
    def download_public_scout_media(media_id: UUID) -> dict[str, str]:
        """Issue one short-lived playback URL for media attached to a public entry."""

        try:
            url = media_service.presign_public_media_download(media_id)
        except FieldCaptureNotFoundError as exc:
            raise not_found() from exc
        except UploadValidationError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        return {"download_url": url}

    @app.post("/v1/media/presign", status_code=status.HTTP_201_CREATED)
    def presign_media(
        request: PresignUploadRequest,
        identity: BetterAuthIdentity = Depends(current_identity),
    ) -> dict[str, object]:
        """Persist an upload intent and issue its server-owned S3 PUT contract."""

        try:
            media_id, upload = media_service.presign_upload(identity.user_id, request)
        except FieldCaptureNotFoundError as exc:
            raise not_found() from exc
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
            raise not_found() from exc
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
            raise not_found() from exc
        except UploadValidationError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        return {"download_url": url}


__all__ = ["register_media_routes"]
