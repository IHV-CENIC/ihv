"""Regression coverage for the map frontend's private Field Capture workspace."""

from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).parents[2]


def test_field_workspace_uses_same_origin_auth_without_coupling_public_map_requests() -> None:
    """Keep private authentication failures isolated from public map loading."""
    entrypoint = (ROOT / "map/frontend/src/main.tsx").read_text()
    workspace = (ROOT / "map/frontend/src/FieldCaptureWorkspace.tsx").read_text()
    account_card = (
        ROOT / "map/frontend/src/components/FieldCaptureAccountCard.tsx"
    ).read_text()
    account_hook = (ROOT / "map/frontend/src/hooks/useFieldCaptureAccount.ts").read_text()
    submission = (
        ROOT / "map/frontend/src/components/FieldCaptureSubmissionForm.tsx"
    ).read_text()
    submission_hook = (
        ROOT / "map/frontend/src/hooks/useFieldCaptureSubmission.ts"
    ).read_text()
    submission_location = (
        ROOT / "map/frontend/src/hooks/useFieldCaptureLocation.ts"
    ).read_text()
    submission_uploads = (
        ROOT / "map/frontend/src/hooks/useFieldCaptureUploads.ts"
    ).read_text()
    coordinate_picker = (
        ROOT / "map/frontend/src/components/GpsCoordinatePicker.tsx"
    ).read_text()
    capture_api = (ROOT / "map/frontend/src/fieldCaptureCaptureApi.ts").read_text()
    scout_controls = (ROOT / "map/frontend/src/components/ScoutModeControls.tsx").read_text()
    scout_mode = (ROOT / "map/frontend/src/hooks/useScoutMode.ts").read_text()
    scout_media_recording = (
        ROOT / "map/frontend/src/hooks/useScoutMediaRecording.ts"
    ).read_text()
    scout_records = (ROOT / "map/frontend/src/components/ScoutRecordsPanel.tsx").read_text()
    scout_records_hook = (
        ROOT / "map/frontend/src/hooks/useScoutPrivateRecords.ts"
    ).read_text()
    scout_route = (ROOT / "map/frontend/src/components/ScoutRouteContext.tsx").read_text()
    auth_client = (ROOT / "map/frontend/src/authClient.ts").read_text()
    catalog_requests = (ROOT / "map/frontend/src/catalog/mapCatalogRequests.ts").read_text()
    nginx_conf = (ROOT / "map/frontend/nginx.conf").read_text()

    assert 'window.location.pathname === "/field-capture"' in entrypoint
    assert 'fetch("/api/auth/token", { credentials: "include" })' in auth_client
    assert "createCaptureSession" in workspace
    assert "FieldCaptureAccountCard" in workspace
    assert "authClient.signIn.social" in account_hook
    assert "authClient.signUp.email" in account_hook
    assert "authClient.signIn.email" in account_hook
    assert "authClient.requestPasswordReset" in account_hook
    assert "authClient.resetPassword" in account_hook
    assert "Forgot password?" in account_card
    assert '"/field-capture?registration=pending"' in account_hook
    assert 'get("registration") === "pending"' in account_hook
    assert "EMAIL_VERIFICATION_PENDING_PATH" in account_hook
    assert 'setAccountMode("verify-email")' in account_hook
    assert "Confirm your email" in account_card
    assert "Check your inbox" in account_card
    assert "Create field account" in account_card
    assert "minLength={8}" in account_card
    assert 'credentials: "omit"' in catalog_requests
    assert "location /field-capture-api/" in nginx_conf
    assert 'proxy_set_header Cookie "";' in nginx_conf
    assert "FieldCaptureSubmissionForm" in workspace
    assert "Start a Scout session" in workspace
    assert 'document.body.classList.add("field-capture-page")' in workspace
    assert "Sign out" in workspace
    assert "navigator.geolocation.getCurrentPosition" in submission_location
    assert "GpsCoordinatePicker" in submission
    assert "onPositionChange={setPickedLocation}" in submission
    assert 'accept="image/*,audio/*,video/*"' in submission
    assert "createCaptureEvent" in submission_hook
    assert "uploadCaptureMedia" in submission_uploads
    assert "captureSessionId?: string | null" in submission
    assert "Standalone field note" in workspace
    assert "WorkspaceSection" in workspace
    assert "Save a note and attachments without starting" in submission
    assert '"/sessions"' in capture_api
    assert '"/events"' in capture_api
    assert '"/media/presign"' in capture_api
    assert "navigator.geolocation.watchPosition" in scout_mode
    assert "TRACK_POINT_INTERVAL_MS = 5_000" in scout_mode
    assert "appendTrackPoint" in scout_mode
    assert "useScoutMediaRecording" in scout_mode
    assert "navigator.mediaDevices.getUserMedia" in scout_media_recording
    assert "new MediaRecorder" in scout_media_recording
    assert "uploadCaptureMedia" in scout_media_recording
    assert 'source: "scout-mode"' in scout_media_recording
    for media_owner in (
        "navigator.mediaDevices",
        "MediaRecorder",
        "createCaptureEvent",
        "uploadCaptureMedia",
    ):
        assert media_owner not in scout_mode
    assert "Start scout mode" in scout_controls
    assert "Record audio" in scout_controls
    assert "Record video" in scout_controls
    assert "media-src 'self' blob: https:" in (ROOT / "map/frontend/index.html").read_text()
    assert "ScoutRecordsPanel" in workspace
    assert "currentUserId={session.user.id}" in workspace
    assert "listScoutRecords" in scout_records_hook
    assert "scoutMediaDownload" in scout_records_hook
    assert "scoutRouteContext" in scout_records_hook
    assert "Your records" in scout_records
    assert "ScoutRouteContext" in scout_route
    assert "Editable transcript" in submission
    assert 'import * as maplibregl from "maplibre-gl"' in coordinate_picker
    assert "new maplibregl.Marker({ draggable: !disabled })" in coordinate_picker
    assert "window.maplibregl" not in coordinate_picker
    assert 'marker.on("dragend"' in coordinate_picker
    assert 'map.on("click"' in coordinate_picker
    assert 'basemapStyle("street")' in coordinate_picker
    assert 'data: "/boundaries.geojson"' in coordinate_picker
    assert 'data: "/sensors.geojson"' in coordinate_picker
    assert "No catalog imagery is active here" in coordinate_picker


def test_account_card_delegates_lifecycle_to_direct_hook_owner() -> None:
    """Keep account effects out of both the workspace shell and presentation component."""
    workspace = (ROOT / "map/frontend/src/FieldCaptureWorkspace.tsx").read_text()
    account_card = (
        ROOT / "map/frontend/src/components/FieldCaptureAccountCard.tsx"
    ).read_text()
    account_hook = (ROOT / "map/frontend/src/hooks/useFieldCaptureAccount.ts").read_text()

    assert 'from "./components/FieldCaptureAccountCard"' in workspace
    assert "<FieldCaptureAccountCard onAuthenticated={refreshSession} />" in workspace
    assert 'from "../hooks/useFieldCaptureAccount"' in account_card
    assert "useFieldCaptureAccount(onAuthenticated)" in account_card
    assert "authClient.useSession()" in workspace
    assert "authClient.signOut()" in workspace
    assert "authClient" not in account_card
    assert "useState" not in account_card
    assert "URLSearchParams" not in account_card
    for account_action in (
        "requestPasswordReset",
        "resetPassword",
        "signIn.email",
        "signIn.social",
        "signUp.email",
        "EMAIL_VERIFICATION_PENDING_PATH",
    ):
        assert account_action not in workspace
        assert account_action not in account_card
        assert account_action in account_hook
    assert "type AccountMode" not in account_card
    assert "useState<AccountMode" not in account_card
    assert "type AccountMode" in account_hook
    assert "useState<AccountMode" in account_hook


def test_submission_form_delegates_lifecycle_to_direct_hook_owners() -> None:
    """Keep presentation, location, uploads, and record submission independently owned."""
    submission = (
        ROOT / "map/frontend/src/components/FieldCaptureSubmissionForm.tsx"
    ).read_text()
    submission_hook = (
        ROOT / "map/frontend/src/hooks/useFieldCaptureSubmission.ts"
    ).read_text()
    location_hook = (ROOT / "map/frontend/src/hooks/useFieldCaptureLocation.ts").read_text()
    uploads_hook = (ROOT / "map/frontend/src/hooks/useFieldCaptureUploads.ts").read_text()

    assert 'from "../hooks/useFieldCaptureSubmission"' in submission
    assert "useFieldCaptureSubmission(captureSessionId, trackedPosition)" in submission
    assert "useState" not in submission
    assert "useEffect" not in submission
    assert "FormEvent" not in submission
    for lifecycle_owner in (
        "navigator.geolocation.getCurrentPosition",
        "createCaptureEvent",
        "uploadCaptureMedia",
        "type RecordScope",
        "type UploadStatus",
        "function mediaKind",
        "Promise.all(files.map",
        "Field record saved.",
    ):
        assert lifecycle_owner not in submission
    assert "useFieldCaptureLocation(sessionId, trackedPosition, setMessage)" in submission_hook
    assert "useFieldCaptureUploads(sessionId)" in submission_hook
    assert "navigator.geolocation.getCurrentPosition" in location_hook
    assert "navigator.geolocation" not in submission_hook
    assert "createCaptureEvent" in submission_hook
    assert "type RecordScope" in submission_hook
    assert "Field record saved." in submission_hook
    assert "uploadCaptureMedia" in uploads_hook
    assert "type UploadStatus" in uploads_hook
    assert "function mediaKind" in uploads_hook
    assert "Promise.all(files.map" in uploads_hook
    for direct_owner in ("uploadCaptureMedia", "type UploadStatus", "function mediaKind"):
        assert direct_owner not in submission_hook
    assert "createCaptureEvent" not in location_hook
    assert "createCaptureEvent" not in uploads_hook
    assert submission_hook.count("export ") == 1
    assert location_hook.count("export ") == 1
    assert uploads_hook.count("export ") == 1
    assert "export function useFieldCaptureSubmission" in submission_hook


def test_field_capture_frontend_uses_direct_api_owners() -> None:
    """Keep transport, capture mutations, Scout requests, and inert records separate."""
    source_root = ROOT / "map/frontend/src"
    contracts = (source_root / "fieldCaptureContracts.ts").read_text()
    transport = (source_root / "fieldCaptureTransport.ts").read_text()
    capture_api = (source_root / "fieldCaptureCaptureApi.ts").read_text()
    scout_api = (source_root / "fieldCaptureScoutApi.ts").read_text()
    frontend_source = "\n".join(
        path.read_text() for path in (*source_root.rglob("*.ts"), *source_root.rglob("*.tsx"))
    )

    assert not (source_root / "fieldCaptureApi.ts").exists()
    assert "fieldCaptureApi" not in frontend_source
    assert 'from "./authClient"' in transport
    assert 'credentials: "omit"' in transport
    assert "fieldCaptureToken" not in capture_api
    assert "fieldCaptureToken" not in scout_api
    assert 'from "./fieldCaptureTransport"' in capture_api
    assert 'from "./fieldCaptureTransport"' in scout_api
    assert '"/sessions"' in capture_api
    assert '"/media/presign"' in capture_api
    assert "`/scout/events" in scout_api
    assert "export type CapturePosition" in contracts
    assert "export type ScoutRecord" in contracts


def test_public_scout_controls_delegate_request_and_map_lifecycle() -> None:
    """Keep public Scout effects out of the control and record presentation components."""
    source_root = ROOT / "map/frontend/src"
    controls = (source_root / "components/ScoutPublicMapControls.tsx").read_text()
    shared_browser = (source_root / "components/ScoutRecordBrowser.tsx").read_text()
    public_records_hook = (source_root / "hooks/useScoutPublicRecords.ts").read_text()
    presentation = (source_root / "scoutRecordPresentation.ts").read_text()

    assert 'from "../hooks/useScoutPublicRecords"' in controls
    assert (
        "useScoutPublicRecords({ mapReady, mapRef, styleRevision, visible, opacity })"
        in controls
    )
    for lifecycle_owner in (
        "useState",
        "useEffect",
        "selectionVersion",
        "listPublicScoutRecords",
        "publicScoutMediaDownload",
        "publicScoutRouteContext",
        "useScoutPublicMapLayer",
    ):
        assert lifecycle_owner not in controls
        assert lifecycle_owner in public_records_hook
    assert "scoutRecordSources" not in shared_browser
    assert "export type ScoutPlayback" not in shared_browser
    assert "export function scoutRecordSources" in presentation
    assert "export type ScoutPlayback" in presentation


def test_private_scout_panel_delegates_owner_lifecycle() -> None:
    """Keep authenticated Scout effects out of the owner-panel presentation."""
    source_root = ROOT / "map/frontend/src"
    panel = (source_root / "components/ScoutRecordsPanel.tsx").read_text()
    private_records_hook = (source_root / "hooks/useScoutPrivateRecords.ts").read_text()

    assert 'from "../hooks/useScoutPrivateRecords"' in panel
    assert "useScoutPrivateRecords(currentUserId, isAdmin)" in panel
    for lifecycle_owner in (
        "useState",
        "useEffect",
        "listScoutRecords",
        "scoutMediaDownload",
        "scoutRouteContext",
        "updateScoutRecordVisibility",
    ):
        assert lifecycle_owner not in panel
        assert lifecycle_owner in private_records_hook
    assert 'userId: isAdmin ? "" : currentUserId' in private_records_hook
    assert (
        'setFilters((current) => ({ ...current, userId: isAdmin ? "" : currentUserId }))'
        in private_records_hook
    )


def test_browser_upload_forwards_server_headers_and_allows_only_known_s3_host() -> None:
    """The shared upload owner must send the full signed contract before completion."""
    import subprocess

    script = r"""
import fs from "node:fs";
import assert from "node:assert/strict";
import { stripTypeScriptTypes } from "node:module";
const source = fs.readFileSync("map/frontend/src/fieldCaptureCaptureApi.ts", "utf8")
    .replace('import { fieldCaptureJson } from "./fieldCaptureTransport";',
             'const fieldCaptureJson = globalThis.fieldCaptureJson;');
const headers = {"Content-Type":"image/png", "x-amz-meta-field-capture-owner":"owner",
                 "x-amz-meta-field-capture-media":"media"};
const calls = [];
globalThis.fieldCaptureJson = async (path, body) => {
    calls.push(path);
    if (path === "/media/presign") {
        assert.equal(body.session_id, undefined);
        return {media_id:"media", upload_url:"https://s3-west.nrp-nautilus.io/signed",
                upload_headers:headers};
    }
};
globalThis.fetch = async (url, options) => {
    assert.equal(url, "https://s3-west.nrp-nautilus.io/signed");
    assert.deepEqual(options.headers, headers);
    assert.equal(options.method, "PUT");
    assert.equal(await options.body.text(), "image");
    calls.push("PUT");
    return {ok:true};
};
const mod = await import("data:text/javascript;base64," +
    Buffer.from(stripTypeScriptTypes(source)).toString("base64"));
await mod.uploadCaptureMedia({blob:new Blob(["image"],{type:"image/png"}),eventId:"event",
                            filename:"photo.png",mediaKind:"photo"});
assert.deepEqual(calls, ["/media/presign", "PUT", "/media/media/complete"]);
"""
    subprocess.run(
        ["node", "--disable-warning=ExperimentalWarning", "--input-type=module", "-e", script],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    import re

    index = (ROOT / "map/frontend/index.html").read_text()
    connect = re.search(r"connect-src ([^;]+)", index).group(1).split()
    assert "https://s3-west.nrp-nautilus.io" in connect
    assert "https:" not in connect and "*" not in connect
