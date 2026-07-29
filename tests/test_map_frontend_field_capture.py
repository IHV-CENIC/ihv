"""Regression coverage for the map frontend's private Field Capture workspace."""

from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).parents[1]


def test_field_workspace_uses_same_origin_auth_without_coupling_public_map_requests() -> None:
    """Keep private authentication failures isolated from public map loading."""
    entrypoint = (ROOT / "map/frontend/src/main.tsx").read_text()
    workspace = (ROOT / "map/frontend/src/FieldCaptureWorkspace.tsx").read_text()
    submission = (
        ROOT / "map/frontend/src/components/FieldCaptureSubmissionForm.tsx"
    ).read_text()
    coordinate_picker = (
        ROOT / "map/frontend/src/components/GpsCoordinatePicker.tsx"
    ).read_text()
    field_capture_api = (ROOT / "map/frontend/src/fieldCaptureApi.ts").read_text()
    scout_controls = (ROOT / "map/frontend/src/components/ScoutModeControls.tsx").read_text()
    scout_mode = (ROOT / "map/frontend/src/hooks/useScoutMode.ts").read_text()
    scout_records = (ROOT / "map/frontend/src/components/ScoutRecordsPanel.tsx").read_text()
    scout_route = (ROOT / "map/frontend/src/components/ScoutRouteContext.tsx").read_text()
    auth_client = (ROOT / "map/frontend/src/authClient.ts").read_text()
    catalog_requests = (ROOT / "map/frontend/src/catalog/mapCatalogRequests.ts").read_text()
    nginx_conf = (ROOT / "map/frontend/nginx.conf").read_text()

    assert 'window.location.pathname === "/field-capture"' in entrypoint
    assert 'fetch("/api/auth/token", { credentials: "include" })' in auth_client
    assert "createCaptureSession" in workspace
    assert "authClient.signIn.oauth2" in workspace
    assert "authClient.signUp.email" in workspace
    assert "authClient.signIn.email" in workspace
    assert "authClient.requestPasswordReset" in workspace
    assert "authClient.resetPassword" in workspace
    assert "Forgot password?" in workspace
    assert '"/field-capture?registration=pending"' in workspace
    assert 'get("registration") === "pending"' in workspace
    assert "EMAIL_VERIFICATION_PENDING_PATH" in workspace
    assert 'setAccountMode("verify-email")' in workspace
    assert "Confirm your email" in workspace
    assert "Check your inbox" in workspace
    assert "Create field account" in workspace
    assert "minLength={8}" in workspace
    assert 'credentials: "omit"' in catalog_requests
    assert "location /field-capture-api/" in nginx_conf
    assert 'proxy_set_header Cookie "";' in nginx_conf
    assert "FieldCaptureSubmissionForm" in workspace
    assert "Start a Scout session" in workspace
    assert 'document.body.classList.add("field-capture-page")' in workspace
    assert "Sign out" in workspace
    assert "navigator.geolocation.getCurrentPosition" in submission
    assert "GpsCoordinatePicker" in submission
    assert "onPositionChange={setPickedLocation}" in submission
    assert 'accept="image/*,audio/*,video/*"' in submission
    assert "createCaptureEvent" in submission
    assert "uploadCaptureMedia" in submission
    assert "captureSessionId?: string | null" in submission
    assert "Standalone field note" in submission
    assert "Save a note and attachments without starting" in submission
    assert '"/sessions"' in field_capture_api
    assert '"/events"' in field_capture_api
    assert '"/media/presign"' in field_capture_api
    assert "navigator.geolocation.watchPosition" in scout_mode
    assert "TRACK_POINT_INTERVAL_MS = 5_000" in scout_mode
    assert "appendTrackPoint" in scout_mode
    assert "navigator.mediaDevices.getUserMedia" in scout_mode
    assert "new MediaRecorder" in scout_mode
    assert "uploadCaptureMedia" in scout_mode
    assert 'source: "scout-mode"' in scout_mode
    assert "Start scout mode" in scout_controls
    assert "Record audio" in scout_controls
    assert "Record video" in scout_controls
    assert "media-src 'self' blob: https:" in (ROOT / "map/frontend/index.html").read_text()
    assert "ScoutRecordsPanel" in workspace
    assert "currentUserId={session.user.id}" in workspace
    assert "listScoutRecords" in scout_records
    assert "scoutMediaDownload" in scout_records
    assert "scoutRouteContext" in scout_records
    assert "Your records" in scout_records
    assert "ScoutRouteContext" in scout_route
    assert "Editable transcript" in submission
    assert "new window.maplibregl.Marker({ draggable: !disabled })" in coordinate_picker
    assert 'marker.on("dragend"' in coordinate_picker
    assert 'map.on("click"' in coordinate_picker
    assert 'basemapStyle("street")' in coordinate_picker
    assert 'data: "/boundaries.geojson"' in coordinate_picker
    assert 'data: "/sensors.geojson"' in coordinate_picker
    assert "No catalog imagery is active here" in coordinate_picker
