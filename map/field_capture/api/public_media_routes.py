"""Register unauthenticated Field Capture public-media playback routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import FastAPI

from map.field_capture.api.http_boundary import media_download_response
from map.field_capture.media_service import FieldCaptureMediaService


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

        return media_download_response(
            lambda: media_service.presign_public_media_download(media_id)
        )


__all__ = ["register_public_media_routes"]
