"""Register authenticated Field Capture session and event write routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import Depends, FastAPI, status

from map.field_capture.api_http import IdentityDependency, not_found
from map.field_capture.auth import BetterAuthIdentity
from map.field_capture.contracts import (
    ScoutEventCreateRequest,
    ScoutEventVisibilityUpdateRequest,
    SessionCreateRequest,
    TrackPointCreateRequest,
)
from map.field_capture.persistence import FieldCaptureNotFoundError
from map.field_capture.repository import FieldCaptureRepository


def register_capture_routes(
    app: FastAPI,
    *,
    repository: FieldCaptureRepository,
    current_identity: IdentityDependency,
) -> None:
    """Register authenticated session, track-point, event, and visibility writes.

    Args:
        app: FastAPI application that receives the route bindings.
        repository: Connection-owning persistence composition root.
        current_identity: Dependency that verifies the caller's bearer token.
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
            raise not_found() from exc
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
            raise not_found() from exc
        return {"event_id": str(event_id)}

    @app.patch("/v1/events/{event_id}/visibility")
    def update_event_visibility(
        event_id: UUID,
        request: ScoutEventVisibilityUpdateRequest,
        identity: BetterAuthIdentity = Depends(current_identity),
    ) -> dict[str, str]:
        """Change public visibility only when the event belongs to the caller."""

        try:
            visibility = repository.scout_event_visibility.set_event_visibility(
                event_id, identity.user_id, request.visibility
            )
        except FieldCaptureNotFoundError as exc:
            raise not_found() from exc
        return {"visibility": visibility}


__all__ = ["register_capture_routes"]
