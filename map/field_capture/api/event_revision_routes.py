"""Register owner-scoped Scout edit, soft-delete, history, and recovery routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import Depends, FastAPI

from map.field_capture.api.http_boundary import IdentityDependency, translate_domain_errors
from map.field_capture.auth import BetterAuthIdentity
from map.field_capture.contracts import (
    ScoutEventEditRequest,
    ScoutEventRestoreRequest,
    ScoutEventRevisionRequest,
)
from map.field_capture.persistence.repository import FieldCaptureRepository


def register_event_revision_routes(
    app: FastAPI,
    *,
    repository: FieldCaptureRepository,
    current_identity: IdentityDependency,
) -> None:
    """Expose retained record changes only through a verified owner identity."""

    @app.patch("/v1/events/{event_id}")
    def edit_event(
        event_id: UUID,
        request: ScoutEventEditRequest,
        identity: BetterAuthIdentity = Depends(current_identity),
    ) -> dict[str, int]:
        with translate_domain_errors():
            revision = repository.scout_event_revisions.edit_event(
                event_id, identity.user_id, request.model_dump(mode="json")
            )
        return {"revision": revision}

    @app.delete("/v1/events/{event_id}")
    def delete_event(
        event_id: UUID,
        request: ScoutEventRevisionRequest,
        identity: BetterAuthIdentity = Depends(current_identity),
    ) -> dict[str, int]:
        with translate_domain_errors():
            revision = repository.scout_event_revisions.delete_event(
                event_id, identity.user_id, request.expected_revision
            )
        return {"revision": revision}

    @app.get("/v1/events/{event_id}/versions")
    def list_event_versions(
        event_id: UUID,
        identity: BetterAuthIdentity = Depends(current_identity),
    ) -> dict[str, object]:
        with translate_domain_errors():
            versions = repository.scout_event_revisions.list_versions(
                event_id, identity.user_id
            )
        return {"versions": versions}

    @app.post("/v1/events/{event_id}/restore")
    def restore_event_version(
        event_id: UUID,
        request: ScoutEventRestoreRequest,
        identity: BetterAuthIdentity = Depends(current_identity),
    ) -> dict[str, int]:
        with translate_domain_errors():
            revision = repository.scout_event_revisions.restore_version(
                event_id, identity.user_id, request.target_revision, request.expected_revision
            )
        return {"revision": revision}


__all__ = ["register_event_revision_routes"]
