"""Preserve route-specific Field Capture error scopes and exception causes."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import UUID

from fastapi import FastAPI, HTTPException
import pytest

from map.field_capture.api.capture_routes import register_capture_routes
from map.field_capture.api.event_revision_routes import register_event_revision_routes
from map.field_capture.api.authenticated_media_routes import (
    register_authenticated_media_routes,
)
from map.field_capture.api.scout_routes import register_scout_routes
from map.field_capture.persistence.ownership import (
    FieldCaptureNotFoundError,
    FieldCaptureRevisionConflictError,
)
from map.field_capture.storage import UploadValidationError


@pytest.mark.parametrize(
    "endpoint_name,upload_status",
    [
        ("add_track_point", None),
        ("create_event", None),
        ("update_event_visibility", None),
        ("list_public_scout_route", None),
        ("list_track_points", None),
        ("presign_media", 400),
        ("complete_media", 409),
        ("create_session", None),
    ],
)
@pytest.mark.parametrize(
    "error_type", [FieldCaptureNotFoundError, UploadValidationError, RuntimeError]
)
def test_route_errors_keep_status_detail_cause_and_scope(
    endpoint_name, upload_status, error_type
):
    """Translate only the failures previously guarded by each individual operation."""

    error = error_type("synthetic domain failure")
    operation = Mock(side_effect=error)
    repository = SimpleNamespace(
        capture_records=SimpleNamespace(
            create_session=operation,
            add_track_point=operation,
            create_event=operation,
        ),
        scout_event_visibility=SimpleNamespace(set_event_visibility=operation),
        scout_routes=SimpleNamespace(
            list_public_track_points=operation, list_track_points=operation
        ),
    )
    media_service = SimpleNamespace(presign_upload=operation, complete_upload=operation)
    app = FastAPI()
    identity = SimpleNamespace(user_id="synthetic-user")
    register_capture_routes(app, repository=repository, current_identity=lambda: identity)
    register_scout_routes(app, repository=repository, current_identity=lambda: identity)
    register_authenticated_media_routes(
        app, media_service=media_service, current_identity=lambda: identity
    )
    endpoint = next(route.endpoint for route in app.routes if route.name == endpoint_name)
    identifier = UUID(int=1)
    request = SimpleNamespace(
        model_dump=Mock(return_value={"synthetic": True}),
        visibility="public",
        started_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        metadata={},
    )
    arguments = {
        "add_track_point": (identifier, request, identity),
        "create_event": (request, identity),
        "update_event_visibility": (identifier, request, identity),
        "list_public_scout_route": (identifier,),
        "list_track_points": (identifier, request.started_at, identity),
        "presign_media": (request, identity),
        "complete_media": (identifier, request, identity),
        "create_session": (request, identity),
    }[endpoint_name]
    expected_status = (
        404
        if error_type is FieldCaptureNotFoundError and endpoint_name != "create_session"
        else upload_status
        if error_type is UploadValidationError
        else None
    )
    with pytest.raises(HTTPException if expected_status else error_type) as raised:
        endpoint(*arguments)
    operation.assert_called_once()
    if expected_status:
        assert raised.value.status_code == expected_status
        assert raised.value.detail == (
            "field-capture record not found" if expected_status == 404 else str(error)
        )
        assert raised.value.__cause__ is error
    else:
        assert raised.value is error


def test_presign_route_returns_required_upload_headers() -> None:
    """The HTTP response retains the storage owner's complete upload contract."""
    from map.field_capture.storage import PresignedUpload

    identifier = UUID("00000000-0000-0000-0000-000000000001")
    upload = PresignedUpload(
        url="https://s3.example.test/upload",
        bucket="private",
        object_key="owned/photo.png",
        expires_in_seconds=300,
        headers={"Content-Type": "image/png"},
    )
    service = SimpleNamespace(presign_upload=Mock(return_value=(identifier, upload)))
    app = FastAPI()
    register_authenticated_media_routes(
        app, media_service=service, current_identity=lambda: None
    )
    endpoint = next(route.endpoint for route in app.routes if route.name == "presign_media")
    result = endpoint(object(), SimpleNamespace(user_id="owner"))
    assert result["upload_headers"] == upload.headers
    assert result["upload_url"] == upload.url


def test_edit_route_returns_conflict_for_a_stale_record_version() -> None:
    """A stale edit receives a 409 so the browser can reload before retrying."""

    operation = Mock(side_effect=FieldCaptureRevisionConflictError("Record changed"))
    repository = SimpleNamespace(scout_event_revisions=SimpleNamespace(edit_event=operation))
    app = FastAPI()
    register_event_revision_routes(app, repository=repository, current_identity=lambda: None)
    endpoint = next(route.endpoint for route in app.routes if route.name == "edit_event")
    identity = SimpleNamespace(user_id="owner")
    request = SimpleNamespace(model_dump=Mock(return_value={"expected_revision": 1}))
    with pytest.raises(HTTPException) as raised:
        endpoint(UUID(int=1), request, identity)
    assert raised.value.status_code == 409
    assert raised.value.detail == "Record changed"
    operation.assert_called_once_with(UUID(int=1), "owner", {"expected_revision": 1})
