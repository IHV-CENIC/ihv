"""Assemble the Better Auth-protected Field Capture FastAPI application.

This module owns environment-backed dependency construction, authentication, middleware,
repository lifecycle, and composition of the direct capture, Scout, public-media, and
authenticated-media route owners.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import FastAPI, Header, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware

from map.field_capture.api.authenticated_media_routes import (
    register_authenticated_media_routes,
)
from map.field_capture.api.capture_routes import register_capture_routes
from map.field_capture.api.event_revision_routes import register_event_revision_routes
from map.field_capture.api.public_media_routes import register_public_media_routes
from map.field_capture.api.read_retry import ReadRetryAfterConnectionDrop
from map.field_capture.api.scout_routes import register_scout_routes
from map.field_capture.auth import (
    AuthenticationError,
    BetterAuthIdentity,
    BetterAuthTokenVerifier,
)
from map.field_capture.media_service import FieldCaptureMediaService
from map.field_capture.persistence.repository import FieldCaptureRepository
from map.field_capture.settings import FieldCaptureSettings
from map.field_capture.storage import S3Presigner


def create_app() -> FastAPI:
    """Create the fail-closed protected field-capture API.

    Returns:
        Configured application with direct route owners, persistence, and media orchestration.
    """

    settings = FieldCaptureSettings.from_env()
    repository = FieldCaptureRepository.from_settings(settings.postgres)
    media_service = FieldCaptureMediaService(settings, repository, S3Presigner(settings.s3))
    verifier = BetterAuthTokenVerifier(settings.better_auth)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        """Close the process database connection when the application stops.

        Yields:
            Control while the application serves requests.
        """

        try:
            yield
        finally:
            repository.close()

    app = FastAPI(
        title="IHV field-capture API",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    # Each GET route only reads, so a GET request can run again after a connection drop.
    app.add_middleware(ReadRetryAfterConnectionDrop, repository=repository)
    if settings.allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.allowed_origins),
            allow_credentials=False,
            allow_methods=["GET", "POST", "PATCH", "DELETE"],
            allow_headers=["Authorization", "Content-Type"],
        )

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

    register_capture_routes(
        app,
        repository=repository,
        current_identity=current_identity,
    )
    register_event_revision_routes(
        app, repository=repository, current_identity=current_identity
    )
    register_scout_routes(
        app,
        repository=repository,
        current_identity=current_identity,
    )
    register_public_media_routes(
        app,
        media_service=media_service,
    )
    register_authenticated_media_routes(
        app,
        media_service=media_service,
        current_identity=current_identity,
    )

    return app
