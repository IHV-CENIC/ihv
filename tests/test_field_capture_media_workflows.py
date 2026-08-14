"""Field Capture media orchestration, storage, and Scout playback regressions."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from field_capture_settings_test_support import field_capture_settings_values
from map.field_capture.contracts import PresignUploadRequest
from map.field_capture.media_job_projection import MediaProcessingJob
from map.field_capture.media_service import FieldCaptureMediaService
from map.field_capture.persistence import FieldCaptureNotFoundError
from map.field_capture.scout_event_projection import ScoutEvent
from map.field_capture.settings import FieldCaptureSettings
from map.field_capture.storage import S3Presigner
from map.field_capture.worker import MediaWorker, MediaWorkerSettings


class _RecordingScoutRepository:
    """Serve deterministic private/public Scout records through direct owner surfaces."""

    def __init__(
        self,
        *,
        event_id: object,
        session_id: object,
        media_id: object,
        observed_at: datetime,
    ) -> None:
        """Store stable identifiers and initialize private-list call history."""

        self.event_id = event_id
        self.session_id = session_id
        self.media_id = media_id
        self.observed_at = observed_at
        self.list_calls: list[tuple[object, dict[str, object]]] = []

    @property
    def media_records(self) -> "_RecordingScoutRepository":
        """Expose the direct private-media test double."""

        return self

    @property
    def scout_event_queries(self) -> "_RecordingScoutRepository":
        """Expose the Scout-event query test double through the composition boundary."""

        return self

    @property
    def scout_event_visibility(self) -> "_RecordingScoutRepository":
        """Expose the Scout-event visibility test double through the composition boundary."""

        return self

    @property
    def scout_routes(self) -> "_RecordingScoutRepository":
        """Expose the Scout-route test double through the composition boundary."""

        return self

    def list_scout_events(self, owner_id: str, **kwargs: object) -> list[ScoutEvent]:
        """Record the private query and return its owner-scoped event."""

        self.list_calls.append((owner_id, kwargs))
        return [
            ScoutEvent(
                event_id=self.event_id,
                session_id=self.session_id,
                owner_id=owner_id,
                event_type="scout_observation",
                severity="high",
                visibility="private",
                observed_at=self.observed_at,
                text="Leafroll pressure",
                longitude=-122.4,
                latitude=38.5,
                source="scout-mode",
                media=[
                    {
                        "media_id": str(self.media_id),
                        "media_kind": "audio",
                        "processing_status": "processed",
                    }
                ],
            )
        ]

    def list_track_points(self, *args: object) -> list[dict[str, object]]:
        """Return the private route only for the expected session and owner."""

        assert args[:2] == (self.session_id, "user_123")
        return [{"latitude": 38.5, "longitude": -122.4}]

    def list_public_scout_events(self, **kwargs: object) -> list[ScoutEvent]:
        """Return the stable public event for the complete public filter contract."""

        assert kwargs == {
            "date_from": None,
            "date_to": None,
            "event_type": "scout_observation",
            "severity": "high",
            "source": "scout-mode",
            "user": "public_scout",
        }
        return [
            ScoutEvent(
                event_id=self.event_id,
                session_id=self.session_id,
                owner_id="public_scout",
                event_type="scout_observation",
                severity="high",
                visibility="public",
                observed_at=self.observed_at,
                text="Shared leafroll pressure",
                longitude=-122.4,
                latitude=38.5,
                source="scout-mode",
                media=[],
            )
        ]

    def set_event_visibility(
        self,
        requested_event_id: object,
        owner_id: str,
        visibility: str,
    ) -> str:
        """Require the verified owner when changing event visibility."""

        assert (requested_event_id, owner_id, visibility) == (
            self.event_id,
            "user_123",
            "public",
        )
        return visibility

    def list_public_track_points(
        self,
        requested_event_id: object,
    ) -> list[dict[str, object]]:
        """Return the public route only for the expected event."""

        assert requested_event_id == self.event_id
        return [{"latitude": 38.5, "longitude": -122.4}]

    def media_storage(
        self,
        requested_media_id: object,
        owner_id: str,
    ) -> dict[str, object]:
        """Return private media storage only for the verified media owner."""

        assert requested_media_id == self.media_id
        assert owner_id == "user_123"
        return {
            "bucket": "ihv-cenic",
            "object_key": "IHV/SCOUT/user_123/private.wav",
            "processing_status": "processed",
        }

    def public_media_storage(self, requested_media_id: object) -> dict[str, object]:
        """Return public media storage without accepting a caller-selected owner."""

        assert requested_media_id == self.media_id
        return {
            "bucket": "ihv-cenic",
            "object_key": "IHV/SCOUT/public_scout/public.wav",
            "processing_status": "processed",
        }


class _RecordingScoutPresigner:
    """Return one expiring URL for the expected private and public object keys."""

    def create_download(self, bucket: str, object_key: str) -> str:
        """Validate the server-owned storage target before signing it."""

        assert bucket == "ihv-cenic"
        assert object_key in {
            "IHV/SCOUT/user_123/private.wav",
            "IHV/SCOUT/public_scout/public.wav",
        }
        return "https://s3.example.test/expiring-playback-url"


def test_media_worker_finalizes_photo_without_starting_stt() -> None:
    """Photo jobs drain from the durable queue without a needless GPU cold start."""

    class RecordingMediaJobs:
        completed: list[tuple[object, object]] = []

        def complete_media_job(self, job_id: object, transcript: object = None) -> None:
            self.completed.append((job_id, transcript))

        def fail_media_job(self, *_: object) -> None:
            raise AssertionError("a photo job must not fail")

    repository = SimpleNamespace(media_jobs=RecordingMediaJobs())
    worker = MediaWorker(
        settings=FieldCaptureSettings.from_env(field_capture_settings_values()),
        worker_settings=MediaWorkerSettings.from_env({}),
        repository=repository,  # type: ignore[arg-type]
        storage=SimpleNamespace(),  # type: ignore[arg-type]
    )
    job = MediaProcessingJob(
        job_id=uuid4(),
        media_id=uuid4(),
        bucket="ihv-cenic",
        object_key="IHV/SCOUT/user/session/media/photo.jpg",
        media_kind="photo",
        content_type="image/jpeg",
        content_length=42,
    )

    worker._process(job)

    assert repository.media_jobs.completed == [(job.job_id, None)]


def test_s3_presign_uses_server_owned_key_and_signed_content_type() -> None:
    """Client filenames cannot select an arbitrary S3 prefix or object key."""

    calls: list[dict[str, object]] = []

    class FakeS3:
        def generate_presigned_url(self, _: str, **kwargs: object) -> str:
            calls.append(kwargs)
            return "https://s3.example.test/signed"

    settings = FieldCaptureSettings.from_env(field_capture_settings_values())
    upload = S3Presigner(settings.s3, FakeS3()).create_upload(
        owner_id="user_123",
        parent_id=uuid4(),
        media_id=uuid4(),
        filename="../../grape-photo.jpg",
        content_type="image/jpeg",
        content_length=42,
    )

    assert upload.object_key.startswith("IHV/SCOUT/user_123/")
    assert upload.object_key.endswith("/grape-photo.jpg")
    assert calls[0]["Params"] and calls[0]["ExpiresIn"] == 900


def test_unauthorized_upload_parent_is_checked_before_s3_presigning() -> None:
    """A caller cannot obtain an S3 URL by guessing another user's event UUID."""

    class RejectingRepository:
        @property
        def media_records(self) -> "RejectingRepository":
            """Expose the direct media-record test double."""

            return self

        def require_owned_media_parent(self, *_: object) -> None:
            raise FieldCaptureNotFoundError("event")

    class RecordingPresigner:
        called = False

        def create_upload(self, **_: object) -> object:
            self.called = True
            raise AssertionError("unauthorized request must not be presigned")

    presigner = RecordingPresigner()
    request = PresignUploadRequest(
        event_id=uuid4(),
        filename="note.m4a",
        media_kind="audio",
        content_type="audio/mp4",
        content_length=42,
    )
    service = FieldCaptureMediaService(
        FieldCaptureSettings.from_env(field_capture_settings_values()),
        RejectingRepository(),
        presigner,  # type: ignore[arg-type]
    )

    with pytest.raises(FieldCaptureNotFoundError):
        service.presign_upload("user_123", request)
    assert presigner.called is False


def test_scout_records_and_playback_remain_scoped_to_the_verified_owner() -> None:
    """The workspace can browse only its own events, routes, and expiring playback URLs."""

    event_id = uuid4()
    session_id = uuid4()
    media_id = uuid4()
    observed_at = datetime.fromisoformat("2026-07-19T12:00:00+00:00")

    repository = _RecordingScoutRepository(
        event_id=event_id,
        session_id=session_id,
        media_id=media_id,
        observed_at=observed_at,
    )
    media_service = FieldCaptureMediaService(
        FieldCaptureSettings.from_env(field_capture_settings_values()),
        repository,  # type: ignore[arg-type]
        _RecordingScoutPresigner(),  # type: ignore[arg-type]
    )

    records = [
        event.to_api_record()
        for event in repository.scout_event_queries.list_scout_events(
            "user_123",
            date_from=None,
            date_to=None,
            event_type="scout_observation",
            severity="high",
            source="scout-mode",
        )
    ]

    assert repository.list_calls == [
        (
            "user_123",
            {
                "date_from": None,
                "date_to": None,
                "event_type": "scout_observation",
                "severity": "high",
                "source": "scout-mode",
            },
        )
    ]
    assert records == [
        {
            "event_id": str(event_id),
            "session_id": str(session_id),
            "owner_id": "user_123",
            "event_type": "scout_observation",
            "severity": "high",
            "visibility": "private",
            "observed_at": "2026-07-19T12:00:00+00:00",
            "text": "Leafroll pressure",
            "longitude": -122.4,
            "latitude": 38.5,
            "source": "scout-mode",
            "media": [
                {
                    "media_id": str(media_id),
                    "media_kind": "audio",
                    "processing_status": "processed",
                }
            ],
        }
    ]
    assert repository.scout_routes.list_track_points(session_id, "user_123", observed_at) == [
        {"latitude": 38.5, "longitude": -122.4}
    ]
    assert media_service.presign_media_download(media_id, "user_123").endswith("playback-url")
    assert (
        repository.scout_event_visibility.set_event_visibility(event_id, "user_123", "public")
        == "public"
    )
    assert [
        event.to_api_record()
        for event in repository.scout_event_queries.list_public_scout_events(
            date_from=None,
            date_to=None,
            event_type="scout_observation",
            severity="high",
            source="scout-mode",
            user="public_scout",
        )
    ] == [
        {
            "event_id": str(event_id),
            "session_id": str(session_id),
            "owner_id": "public_scout",
            "event_type": "scout_observation",
            "severity": "high",
            "visibility": "public",
            "observed_at": "2026-07-19T12:00:00+00:00",
            "text": "Shared leafroll pressure",
            "longitude": -122.4,
            "latitude": 38.5,
            "source": "scout-mode",
            "media": [],
        }
    ]
    assert repository.scout_routes.list_public_track_points(event_id) == [
        {"latitude": 38.5, "longitude": -122.4}
    ]
    assert media_service.presign_public_media_download(media_id).endswith("playback-url")


def test_scout_owner_boundaries_remain_direct_across_backend_and_frontend() -> None:
    """Keep owner filtering and private/public orchestration at their direct sources."""

    repository_source = Path("map/field_capture/repository.py").read_text()
    scout_event_queries_source = Path("map/field_capture/scout_event_queries.py").read_text()
    scout_event_visibility_source = Path(
        "map/field_capture/scout_event_visibility.py"
    ).read_text()
    scout_routes_source = Path("map/field_capture/scout_routes.py").read_text()
    media_records_source = Path("map/field_capture/media_records.py").read_text()
    media_service_source = Path("map/field_capture/media_service.py").read_text()
    api_source = Path("map/field_capture/api.py").read_text()
    capture_route_source = Path("map/field_capture/api_capture_routes.py").read_text()
    scout_route_source = Path("map/field_capture/api_scout_routes.py").read_text()
    authenticated_media_route_source = Path(
        "map/field_capture/api_authenticated_media_routes.py"
    ).read_text()
    public_media_route_source = Path(
        "map/field_capture/api_public_media_routes.py"
    ).read_text()
    media_route_source = authenticated_media_route_source + public_media_route_source
    schema_source = Path("map/field_capture/schema.py").read_text()
    frontend_transport = Path("map/frontend/src/fieldCaptureTransport.ts").read_text()
    public_controls = Path(
        "map/frontend/src/components/ScoutPublicMapControls.tsx"
    ).read_text()
    public_records_hook = Path("map/frontend/src/hooks/useScoutPublicRecords.ts").read_text()
    private_controls = Path("map/frontend/src/components/ScoutRecordsPanel.tsx").read_text()
    private_records_hook = Path("map/frontend/src/hooks/useScoutPrivateRecords.ts").read_text()
    shared_browser = Path("map/frontend/src/components/ScoutRecordBrowser.tsx").read_text()
    public_layer = Path("map/frontend/src/hooks/useScoutPublicMapLayer.ts").read_text()
    assert "event.owner_id = %s" in scout_event_queries_source
    assert "event.visibility = 'public'" in scout_event_queries_source
    assert "where event_id = %s and owner_id = %s" in scout_event_visibility_source
    assert "visibility = 'public'" in scout_routes_source
    assert "visibility = 'public'" in media_records_source
    assert "def list_scout_events" not in repository_source
    assert "def public_media_storage" not in repository_source
    assert not Path("map/field_capture/scout_events.py").exists()
    assert not Path("map/field_capture/scout_records.py").exists()
    assert "def list_scout_events" not in media_service_source
    assert ".media_records.media_storage" in media_service_source
    assert ".media_records.public_media_storage" in media_service_source
    assert ".scout_event_queries.list_scout_events" in scout_route_source
    assert ".scout_event_visibility.set_event_visibility" in capture_route_source
    assert ".scout_routes.list_track_points" in scout_route_source
    assert "event.to_api_record()" in scout_route_source
    assert "from map.field_capture.service" not in api_source
    assert "from map.field_capture.service" not in capture_route_source
    assert "from map.field_capture.service" not in scout_route_source
    assert "from map.field_capture.service" not in media_route_source
    assert "add column if not exists visibility" in schema_source
    assert '@app.get("/v1/scout/events")' in scout_route_source
    assert '@app.get("/v1/public/scout/events")' in scout_route_source
    assert '@app.patch("/v1/events/{event_id}/visibility")' in capture_route_source
    assert "identity: BetterAuthIdentity = Depends(current_identity)" in scout_route_source
    assert "user != identity.user_id" in scout_route_source
    assert '@app.get("/v1/media/{media_id}/download")' in authenticated_media_route_source
    assert "/v1/public/scout/media" not in authenticated_media_route_source
    assert "/v1/media/presign" not in public_media_route_source
    assert "fetch(`/field-capture-api/v1/public${path}`" in frontend_transport
    assert 'credentials: "omit"' in frontend_transport
    assert "listPublicScoutRecords" in public_records_hook
    assert "publicScoutMediaDownload" in public_records_hook
    assert "publicScoutRouteContext" in public_records_hook
    assert "listPublicScoutRecords" not in public_controls
    assert "publicScoutMediaDownload" not in public_controls
    assert "publicScoutRouteContext" not in public_controls
    assert "listScoutRecords" in private_records_hook
    assert "updateScoutRecordVisibility" in private_records_hook
    assert "listScoutRecords" not in private_controls
    assert "updateScoutRecordVisibility" not in private_controls
    assert "ScoutRecordFilterFields" in public_controls
    assert "ScoutRecordFilterFields" in private_controls
    assert 'className="scout-record-filters"' in shared_browser
    assert 'className="scout-record-list"' in shared_browser
    assert "listPublicScoutRecords" not in shared_browser
    assert "listScoutRecords" not in shared_browser
    assert "SCOUT_PUBLIC_POINT_LAYER_ID" in public_layer
