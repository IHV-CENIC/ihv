"""Register unauthenticated Field Capture public-media playback routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import FastAPI, HTTPException, status

from map.field_capture.api_http import not_found
from map.field_capture.media_service import FieldCaptureMediaService
from map.field_capture.persistence import FieldCaptureNotFoundError
from map.field_capture.storage import UploadValidationError


def register_public_media_routes(
    app: FastAPI,
    *,
    media_service: FieldCaptureMediaService,
) -> None:
    """Register visibility-gated public Scout media playback.

    Args:
        app: FastAPI application that receives the route binding.
        media_service: Cross-boundary playback workflow owner.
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


__all__ = ["register_public_media_routes"]
