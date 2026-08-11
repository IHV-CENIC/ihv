"""Register public and owner-scoped Field Capture Scout read routes."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import Depends, FastAPI

from map.field_capture.api_http import IdentityDependency, not_found
from map.field_capture.auth import BetterAuthIdentity
from map.field_capture.persistence import FieldCaptureNotFoundError
from map.field_capture.repository import FieldCaptureRepository


def register_scout_routes(
    app: FastAPI,
    *,
    repository: FieldCaptureRepository,
    current_identity: IdentityDependency,
) -> None:
    """Register public and authenticated Scout collection and route-context reads.

    Args:
        app: FastAPI application that receives the route bindings.
        repository: Persistence root exposing the direct Scout event and route owners.
        current_identity: Dependency that verifies the caller's bearer token.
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
                for event in repository.scout_event_queries.list_public_scout_events(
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
            points = repository.scout_routes.list_public_track_points(event_id)
        except FieldCaptureNotFoundError as exc:
            raise not_found() from exc
        return {"track_points": points}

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
            raise not_found()
        return {
            "events": [
                event.to_api_record()
                for event in repository.scout_event_queries.list_scout_events(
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
            points = repository.scout_routes.list_track_points(
                session_id, identity.user_id, observed_at
            )
        except FieldCaptureNotFoundError as exc:
            raise not_found() from exc
        return {"track_points": points}


__all__ = ["register_scout_routes"]
