"""Regression coverage for the protected field-capture service scaffold."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
import yaml

import map.field_capture.media_service as field_capture_media_service
import map.field_capture.persistence as field_capture_persistence
from map.field_capture.auth import BetterAuthTokenVerifier
from map.field_capture.contracts import PresignUploadRequest
from map.field_capture.media_service import FieldCaptureMediaService
from map.field_capture.media_jobs import MediaJobRepository, MediaProcessingJob
from map.field_capture.persistence import FieldCaptureNotFoundError, json_adapter
from map.field_capture.repository import FieldCaptureRepository
from map.field_capture.scout_records import (
    ScoutEvent,
    ScoutRecordRepository,
    _scout_event_filter_terms,
)
from map.field_capture.settings import ConfigurationError, FieldCaptureSettings
from map.field_capture.storage import S3Presigner
from map.field_capture.stt_runtime import (
    CANARY_QWEN_MODEL,
    CanarySettings,
    SttConfigurationError,
)
from map.field_capture.worker import MediaWorker, MediaWorkerSettings


def test_media_service_exposes_only_cross_boundary_orchestration() -> None:
    """Keep direct persistence operations out of the media-specific service."""

    assert field_capture_media_service.__all__ == ["FieldCaptureMediaService"]
    assert "FieldCaptureNotFoundError" not in field_capture_media_service.__dict__
    assert "UploadValidationError" not in field_capture_media_service.__dict__
    for forwarded_name in (
        "create_session",
        "add_track_point",
        "create_event",
        "list_scout_events",
        "list_track_points",
        "list_public_scout_events",
        "set_event_visibility",
        "list_public_track_points",
    ):
        assert forwarded_name not in FieldCaptureMediaService.__dict__
    assert not Path("map/field_capture/service.py").exists()


def test_shared_ownership_predicates_preserve_private_authorization_contracts() -> None:
    """Authorize aggregate and Scout persistence through one direct database boundary."""

    class Cursor:
        def __init__(self, connection: "Connection") -> None:
            self.connection = connection

        def __enter__(self) -> "Cursor":
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def execute(self, query: str, parameters: tuple[object, object]) -> None:
            self.connection.queries.append((query, parameters))

        def fetchone(self) -> object:
            return self.connection.rows.pop(0)

    class Connection:
        def __init__(self, rows: list[object]) -> None:
            self.rows = rows
            self.queries: list[tuple[str, tuple[object, object]]] = []

        def __enter__(self) -> "Connection":
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def cursor(self) -> Cursor:
            return Cursor(self)

    session_id = uuid4()
    event_id = uuid4()
    owner_id = "user_123"
    connection = Connection([(1,), (1,)])

    field_capture_persistence.require_owned_session(connection, "gis", session_id, owner_id)
    field_capture_persistence.require_owned_event(connection, "gis", event_id, owner_id)

    assert connection.queries == [
        (
            "select 1 from gis.field_capture_sessions where session_id = %s and owner_id = %s",
            (session_id, owner_id),
        ),
        (
            "select 1 from gis.field_capture_events where event_id = %s and owner_id = %s",
            (event_id, owner_id),
        ),
    ]

    with pytest.raises(FieldCaptureNotFoundError, match=str(session_id)):
        field_capture_persistence.require_owned_session(
            Connection([None]), "gis", session_id, owner_id
        )

    assert set(field_capture_persistence.__all__) == {
        "FieldCaptureNotFoundError",
        "json_adapter",
        "require_owned_event",
        "require_owned_session",
    }
    assert "_require_owned_session" not in FieldCaptureRepository.__dict__
    assert "_require_owned_parent" not in FieldCaptureRepository.__dict__
    assert "_require_owned_session" not in ScoutRecordRepository.__dict__


def _settings_values() -> dict[str, str]:
    return {
        "FIELD_CAPTURE_BETTER_AUTH_ISSUER": "https://map.example.test",
        "FIELD_CAPTURE_BETTER_AUTH_JWKS_URL": "https://auth.example.test/api/auth/jwks",
        "FIELD_CAPTURE_BETTER_AUTH_AUDIENCE": "field-capture-api",
        "FIELD_CAPTURE_S3_BUCKET": "ihv-cenic",
        "FIELD_CAPTURE_S3_ENDPOINT_URL": "https://s3.example.test",
        "FIELD_CAPTURE_S3_REGION": "us-west-2",
        "FIELD_CAPTURE_UPLOAD_PREFIX": "IHV/SCOUT",
        "FIELD_CAPTURE_S3_ACCESS_KEY_ID": "s3-key",
        "FIELD_CAPTURE_S3_SECRET_ACCESS_KEY": "s3-secret",
        "FIELD_CAPTURE_POSTGRES_HOST": "map-postgis",
        "FIELD_CAPTURE_POSTGRES_DATABASE": "ihv-cenic",
        "FIELD_CAPTURE_POSTGRES_USER": "ihv-cenic",
        "FIELD_CAPTURE_POSTGRES_PASSWORD": "database-password",
        "FIELD_CAPTURE_STT_URL": "http://map-field-capture-stt:8080/v1/audio/transcriptions",
        "FIELD_CAPTURE_STT_API_KEY": "stt-secret",
        "FIELD_CAPTURE_STT_MODEL": CANARY_QWEN_MODEL,
    }


def test_settings_require_explicit_better_auth_s3_postgis_and_stt_contracts() -> None:
    """Missing secrets fail before an accidentally public API can start."""

    settings = FieldCaptureSettings.from_env(_settings_values())

    assert settings.better_auth.audience == "field-capture-api"
    assert settings.s3.bucket == "ihv-cenic"
    assert settings.s3.presign_ttl_seconds == 900
    assert settings.postgres.host == "map-postgis"
    assert settings.stt.model == CANARY_QWEN_MODEL

    default_prefix_values = _settings_values()
    del default_prefix_values["FIELD_CAPTURE_UPLOAD_PREFIX"]
    assert FieldCaptureSettings.from_env(default_prefix_values).s3.upload_prefix == "IHV/SCOUT"

    internal_stt_values = _settings_values()
    del internal_stt_values["FIELD_CAPTURE_STT_API_KEY"]
    assert FieldCaptureSettings.from_env(internal_stt_values).stt.api_key is None

    values = _settings_values()
    del values["FIELD_CAPTURE_BETTER_AUTH_JWKS_URL"]
    with pytest.raises(
        ConfigurationError, match="FIELD_CAPTURE_BETTER_AUTH_JWKS_URL is required"
    ):
        FieldCaptureSettings.from_env(values)


def test_settings_reject_generic_s3_and_postgis_compatibility_aliases() -> None:
    """Field-capture processes accept only their dedicated configuration contract."""

    legacy_aliases = {
        "FIELD_CAPTURE_S3_BUCKET": "S3_BUCKET",
        "FIELD_CAPTURE_S3_ACCESS_KEY_ID": "AWS_ACCESS_KEY_ID",
        "FIELD_CAPTURE_S3_SECRET_ACCESS_KEY": "AWS_SECRET_ACCESS_KEY",
        "FIELD_CAPTURE_POSTGRES_HOST": "POSTGRES_HOST",
        "FIELD_CAPTURE_POSTGRES_DATABASE": "POSTGRES_DB",
        "FIELD_CAPTURE_POSTGRES_USER": "POSTGRES_USER",
        "FIELD_CAPTURE_POSTGRES_PASSWORD": "POSTGRES_PASSWORD",
    }

    for required_name, generic_name in legacy_aliases.items():
        values = _settings_values()
        values[generic_name] = values.pop(required_name)

        with pytest.raises(ConfigurationError, match=f"{required_name} is required"):
            FieldCaptureSettings.from_env(values)

    endpoint_values = _settings_values()
    endpoint_values["S3_ENDPOINT_URL"] = endpoint_values.pop("FIELD_CAPTURE_S3_ENDPOINT_URL")
    assert FieldCaptureSettings.from_env(endpoint_values).s3.endpoint_url is None

    default_values = _settings_values()
    default_values.pop("FIELD_CAPTURE_S3_REGION")
    default_values["AWS_DEFAULT_REGION"] = "eu-west-1"
    default_values["FIELD_CAPTURE_POSTGRES_PORT"] = "6543"
    default_values["PGPORT"] = default_values.pop("FIELD_CAPTURE_POSTGRES_PORT")
    settings = FieldCaptureSettings.from_env(default_values)
    assert settings.s3.region == "us-west-2"
    assert settings.postgres.port == 5432


def test_repository_connection_registers_psycopg_uuid_adaptation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """All session, event, and media UUID parameters must be writable through psycopg2."""

    connection = object()
    connect_calls: list[dict[str, object]] = []
    register_calls: list[object] = []

    def connect(**kwargs: object) -> object:
        connect_calls.append(kwargs)
        return connection

    def register_uuid(*, conn_or_curs: object) -> None:
        register_calls.append(conn_or_curs)

    monkeypatch.setitem(
        __import__("sys").modules,
        "psycopg2",
        SimpleNamespace(connect=connect),
    )
    monkeypatch.setitem(
        __import__("sys").modules,
        "psycopg2.extras",
        SimpleNamespace(register_uuid=register_uuid),
    )

    repository = FieldCaptureRepository.from_settings(
        FieldCaptureSettings.from_env(_settings_values()).postgres
    )

    assert repository.connection is connection
    assert register_calls == [connection]
    assert connect_calls == [
        {
            "dbname": "ihv-cenic",
            "host": "map-postgis",
            "password": "database-password",
            "port": 5432,
            "user": "ihv-cenic",
        }
    ]


def test_repository_reopens_a_closed_settings_connection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Public API reads recover when Postgres drops the process-owned idle connection."""

    class Connection:
        def __init__(self) -> None:
            self.closed = 0

    initial_connection = Connection()
    replacement_connection = Connection()
    connections = iter([initial_connection, replacement_connection])
    register_calls: list[Connection] = []

    def connect(**_: object) -> Connection:
        return next(connections)

    def register_uuid(*, conn_or_curs: Connection) -> None:
        register_calls.append(conn_or_curs)

    monkeypatch.setitem(
        __import__("sys").modules,
        "psycopg2",
        SimpleNamespace(connect=connect),
    )
    monkeypatch.setitem(
        __import__("sys").modules,
        "psycopg2.extras",
        SimpleNamespace(register_uuid=register_uuid),
    )

    repository = FieldCaptureRepository.from_settings(
        FieldCaptureSettings.from_env(_settings_values()).postgres
    )
    initial_connection.closed = 1

    assert repository.connection is replacement_connection
    assert register_calls == [initial_connection, replacement_connection]


def test_public_scout_queries_complete_their_database_transaction() -> None:
    """Keep public reads from holding a relation lock across unrelated requests."""

    class Cursor:
        def __enter__(self) -> "Cursor":
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def execute(self, *_: object) -> None:
            return None

        def fetchall(self) -> list[object]:
            return []

    class Connection:
        def __init__(self) -> None:
            self.transaction_exits = 0

        def __enter__(self) -> "Connection":
            return self

        def __exit__(self, *_: object) -> None:
            self.transaction_exits += 1

        def cursor(self) -> Cursor:
            return Cursor()

    connection = Connection()
    repository = FieldCaptureRepository(connection)

    assert repository.scout_records.list_public_scout_events() == []
    assert connection.transaction_exits == 1


def test_scout_event_filter_terms_preserve_parameter_order_without_access_scope() -> None:
    """Shared Scout filters cannot choose the owner or public-visibility boundary."""

    date_from = datetime.fromisoformat("2026-07-19T12:00:00+00:00")
    date_to = datetime.fromisoformat("2026-07-20T12:00:00+00:00")

    conditions, parameters = _scout_event_filter_terms(
        date_from=date_from,
        date_to=date_to,
        event_type="scout_observation",
        severity="high",
        source="scout-mode",
    )

    assert conditions == [
        "event.observed_at >= %s",
        "event.observed_at <= %s",
        "event.event_type = %s",
        "event.severity = %s",
        "coalesce(event.record #>> '{metadata,source}', '') = %s",
    ]
    assert parameters == [
        date_from,
        date_to,
        "scout_observation",
        "high",
        "scout-mode",
    ]
    assert all("event.owner_id" not in condition for condition in conditions)
    assert all("event.visibility" not in condition for condition in conditions)


def test_scout_event_queries_prepend_their_own_access_scope() -> None:
    """Private and public reads retain their distinct access predicates and parameter order."""

    calls: list[tuple[str, list[object]]] = []
    date_from = datetime.fromisoformat("2026-07-19T12:00:00+00:00")

    class Cursor:
        def __enter__(self) -> "Cursor":
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def execute(self, query: str, parameters: list[object]) -> None:
            calls.append((query, parameters))

        def fetchall(self) -> list[object]:
            return []

    class Connection:
        def __enter__(self) -> "Connection":
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def cursor(self) -> Cursor:
            return Cursor()

    repository = FieldCaptureRepository(Connection())

    assert isinstance(repository.scout_records, ScoutRecordRepository)
    assert (
        repository.scout_records.list_scout_events(
            "owner_123", date_from=date_from, event_type="scout_observation"
        )
        == []
    )
    assert (
        repository.scout_records.list_public_scout_events(
            date_from=date_from, event_type="scout_observation", user="public_scout"
        )
        == []
    )

    private_query, private_parameters = calls[0]
    public_query, public_parameters = calls[1]
    assert "where event.owner_id = %s and event.observed_at >= %s" in private_query
    assert private_parameters == ["owner_123", date_from, "scout_observation"]
    assert "where event.visibility = 'public' and event.observed_at >= %s" in public_query
    assert public_parameters == [date_from, "scout_observation", "public_scout"]


def test_field_capture_json_adapter_requires_the_packaged_psycopg_driver(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep field-capture JSON writes on the image's explicit psycopg2 contract."""

    source = Path("map/field_capture/persistence.py").read_text(encoding="utf-8")

    class Json:
        def __init__(self, value: object) -> None:
            self.value = value

    monkeypatch.setitem(
        __import__("sys").modules, "psycopg2.extras", SimpleNamespace(Json=Json)
    )

    adapted = json_adapter({"capture": "record"})

    assert isinstance(adapted, Json)
    assert adapted.value == {"capture": "record"}
    assert "except ImportError" not in source


def test_media_job_owner_retains_atomic_claim_sql_and_repository_binds_it() -> None:
    """Keep queue persistence direct while the aggregate supplies its live connection."""

    job_id = uuid4()
    media_id = uuid4()
    executed: list[str] = []

    class Cursor:
        def __enter__(self) -> "Cursor":
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def execute(self, query: str, _: object = None) -> None:
            executed.append(query)

        def fetchone(self) -> tuple[object, ...]:
            return (
                job_id,
                media_id,
                "ihv-cenic",
                "IHV/SCOUT/user/session/media/audio.webm",
                "audio",
                "audio/webm",
                42,
            )

    class Connection:
        def __enter__(self) -> "Connection":
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def cursor(self) -> Cursor:
            return Cursor()

    connection = Connection()
    aggregate = FieldCaptureRepository(connection)

    assert isinstance(aggregate.media_jobs, MediaJobRepository)
    assert aggregate.media_jobs.connection is connection
    assert aggregate.media_jobs.schema == "gis"
    assert aggregate.media_jobs.claim_next_media_job() == MediaProcessingJob(
        job_id=job_id,
        media_id=media_id,
        bucket="ihv-cenic",
        object_key="IHV/SCOUT/user/session/media/audio.webm",
        media_kind="audio",
        content_type="audio/webm",
        content_length=42,
    )
    assert "for update skip locked" in executed[0]

    repository_source = Path("map/field_capture/repository.py").read_text(encoding="utf-8")
    media_job_source = Path("map/field_capture/media_jobs.py").read_text(encoding="utf-8")
    worker_source = Path("map/field_capture/worker.py").read_text(encoding="utf-8")

    assert "for update skip locked" not in repository_source
    assert "class MediaProcessingJob" not in repository_source
    assert "def json_adapter" not in repository_source
    for method_name in (
        "queue_media_processing",
        "claim_next_media_job",
        "complete_media_job",
        "fail_media_job",
        "requeue_stale_media_jobs",
    ):
        assert method_name not in FieldCaptureRepository.__dict__
    assert "class MediaProcessingJob" in media_job_source
    assert "from map.field_capture.media_jobs import MediaProcessingJob" in worker_source
    assert ".media_jobs.claim_next_media_job" in worker_source
    assert ".media_jobs.queue_media_processing" in Path(
        "map/field_capture/media_service.py"
    ).read_text(encoding="utf-8")


def test_better_auth_verifier_requires_a_valid_bearer_claim_set(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The verifier passes configured issuer/audience into cryptographic JWT decoding."""

    decode_calls: list[dict[str, object]] = []

    class FakeJwks:
        def __init__(self, url: str) -> None:
            assert url.endswith("/api/auth/jwks")

        def get_signing_key_from_jwt(self, token: str) -> object:
            assert token == "signed-token"
            return SimpleNamespace(key="public-key")

    def decode(token: str, key: str, **kwargs: object) -> dict[str, object]:
        assert token == "signed-token"
        assert key == "public-key"
        decode_calls.append(kwargs)
        return {"sub": "user_123", "exp": 1, "iat": 1}

    monkeypatch.setitem(
        __import__("sys").modules,
        "jwt",
        SimpleNamespace(PyJWKClient=FakeJwks, decode=decode),
    )
    identity = BetterAuthTokenVerifier(
        FieldCaptureSettings.from_env(_settings_values()).better_auth
    ).verify_header("Bearer signed-token")

    assert identity.user_id == "user_123"
    assert decode_calls == [
        {
            "algorithms": ["EdDSA"],
            "audience": "field-capture-api",
            "issuer": "https://map.example.test",
            "options": {"require": ["exp", "iat", "sub"]},
        }
    ]


def test_internal_canary_runtime_accepts_only_the_selected_model(
    tmp_path: Path,
) -> None:
    """The internal endpoint cannot be used to fetch a caller-selected Hugging Face model."""

    settings = CanarySettings.from_env({"FIELD_CAPTURE_STT_WORK_DIR": str(tmp_path)})

    assert settings.model == CANARY_QWEN_MODEL
    assert settings.segment_seconds == 35

    with pytest.raises(SttConfigurationError, match="FIELD_CAPTURE_STT_MODEL"):
        CanarySettings.from_env(
            {
                "FIELD_CAPTURE_STT_WORK_DIR": str(tmp_path),
                "FIELD_CAPTURE_STT_MODEL": "other/model",
            }
        )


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
        settings=FieldCaptureSettings.from_env(_settings_values()),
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

    settings = FieldCaptureSettings.from_env(_settings_values())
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
        FieldCaptureSettings.from_env(_settings_values()),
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

    class RecordingRepository:
        list_calls: list[tuple[object, dict[str, object]]] = []

        @property
        def scout_records(self) -> "RecordingRepository":
            """Expose this focused test double through the aggregate composition boundary."""

            return self

        def list_scout_events(self, owner_id: str, **kwargs: object) -> list[ScoutEvent]:
            self.list_calls.append((owner_id, kwargs))
            return [
                ScoutEvent(
                    event_id=event_id,
                    session_id=session_id,
                    owner_id=owner_id,
                    event_type="scout_observation",
                    severity="high",
                    visibility="private",
                    observed_at=observed_at,
                    text="Leafroll pressure",
                    longitude=-122.4,
                    latitude=38.5,
                    source="scout-mode",
                    media=[
                        {
                            "media_id": str(media_id),
                            "media_kind": "audio",
                            "processing_status": "processed",
                        }
                    ],
                )
            ]

        def list_track_points(self, *args: object) -> list[dict[str, object]]:
            assert args[:2] == (session_id, "user_123")
            return [{"latitude": 38.5, "longitude": -122.4}]

        def list_public_scout_events(self, **kwargs: object) -> list[ScoutEvent]:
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
                    event_id=event_id,
                    session_id=session_id,
                    owner_id="public_scout",
                    event_type="scout_observation",
                    severity="high",
                    visibility="public",
                    observed_at=observed_at,
                    text="Shared leafroll pressure",
                    longitude=-122.4,
                    latitude=38.5,
                    source="scout-mode",
                    media=[],
                )
            ]

        def set_event_visibility(
            self, requested_event_id: object, owner_id: str, visibility: str
        ) -> str:
            assert (requested_event_id, owner_id, visibility) == (
                event_id,
                "user_123",
                "public",
            )
            return visibility

        def list_public_track_points(
            self, requested_event_id: object
        ) -> list[dict[str, object]]:
            assert requested_event_id == event_id
            return [{"latitude": 38.5, "longitude": -122.4}]

        def media_storage(
            self, requested_media_id: object, owner_id: str
        ) -> dict[str, object]:
            assert requested_media_id == media_id
            assert owner_id == "user_123"
            return {
                "bucket": "ihv-cenic",
                "object_key": "IHV/SCOUT/user_123/private.wav",
                "processing_status": "processed",
            }

        def public_media_storage(self, requested_media_id: object) -> dict[str, object]:
            assert requested_media_id == media_id
            return {
                "bucket": "ihv-cenic",
                "object_key": "IHV/SCOUT/public_scout/public.wav",
                "processing_status": "processed",
            }

    class RecordingPresigner:
        def create_download(self, bucket: str, object_key: str) -> str:
            assert bucket == "ihv-cenic"
            assert object_key in {
                "IHV/SCOUT/user_123/private.wav",
                "IHV/SCOUT/public_scout/public.wav",
            }
            return "https://s3.example.test/expiring-playback-url"

    repository = RecordingRepository()
    media_service = FieldCaptureMediaService(
        FieldCaptureSettings.from_env(_settings_values()),
        repository,  # type: ignore[arg-type]
        RecordingPresigner(),  # type: ignore[arg-type]
    )

    records = [
        event.to_api_record()
        for event in repository.scout_records.list_scout_events(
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
    assert repository.scout_records.list_track_points(session_id, "user_123", observed_at) == [
        {"latitude": 38.5, "longitude": -122.4}
    ]
    assert media_service.presign_media_download(media_id, "user_123").endswith("playback-url")
    assert (
        repository.scout_records.set_event_visibility(event_id, "user_123", "public")
        == "public"
    )
    assert [
        event.to_api_record()
        for event in repository.scout_records.list_public_scout_events(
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
    assert repository.scout_records.list_public_track_points(event_id) == [
        {"latitude": 38.5, "longitude": -122.4}
    ]
    assert media_service.presign_public_media_download(media_id).endswith("playback-url")

    repository_source = Path("map/field_capture/repository.py").read_text()
    scout_records_source = Path("map/field_capture/scout_records.py").read_text()
    media_service_source = Path("map/field_capture/media_service.py").read_text()
    api_source = Path("map/field_capture/api.py").read_text()
    schema_source = Path("map/field_capture/schema.py").read_text()
    frontend_api = Path("map/frontend/src/fieldCaptureApi.ts").read_text()
    public_controls = Path(
        "map/frontend/src/components/ScoutPublicMapControls.tsx"
    ).read_text()
    public_layer = Path("map/frontend/src/hooks/useScoutPublicMapLayer.ts").read_text()
    assert "event.owner_id = %s" in scout_records_source
    assert "event.visibility = 'public'" in scout_records_source
    assert "def list_scout_events" not in repository_source
    assert "def public_media_storage" not in repository_source
    assert "def list_scout_events" not in media_service_source
    assert ".scout_records.list_scout_events" in api_source
    assert "event.to_api_record()" in api_source
    assert "from map.field_capture.service" not in api_source
    assert "add column if not exists visibility" in schema_source
    assert '@app.get("/v1/scout/events")' in api_source
    assert '@app.get("/v1/public/scout/events")' in api_source
    assert '@app.patch("/v1/events/{event_id}/visibility")' in api_source
    assert "identity: BetterAuthIdentity = Depends(current_identity)" in api_source
    assert "user != identity.user_id" in api_source
    assert '@app.get("/v1/media/{media_id}/download")' in api_source
    assert "fetch(`/field-capture-api/v1/public${path}`" in frontend_api
    assert 'credentials: "omit"' in frontend_api
    assert "listPublicScoutRecords" in public_controls
    assert "publicScoutMediaDownload" in public_controls
    assert "publicScoutRouteContext" in public_controls
    assert "SCOUT_PUBLIC_POINT_LAYER_ID" in public_layer


def test_field_capture_manifest_wires_secrets_and_init_migration() -> None:
    """The API stays ClusterIP-only and starts only after schema setup."""

    documents = [
        document
        for document in yaml.safe_load_all(Path("map/k8s/field-capture.yaml").read_text())
        if document
    ]
    deployment = next(document for document in documents if document["kind"] == "Deployment")
    service = next(document for document in documents if document["kind"] == "Service")
    pod_spec = deployment["spec"]["template"]["spec"]
    init = pod_spec["initContainers"][0]
    api = pod_spec["containers"][0]

    assert deployment["metadata"]["name"] == "map-field-capture-api"
    assert init["command"] == ["python", "-m", "map.field_capture.migrate"]
    assert init["image"] == "__MAP_FIELD_CAPTURE_IMAGE__"
    assert api["readinessProbe"]["httpGet"]["path"] == "/healthz"
    assert pod_spec["automountServiceAccountToken"] is False
    for container in (init, api):
        assert [item["secretRef"]["name"] for item in container["envFrom"]] == [
            "map-field-capture-runtime"
        ]
        env = {item["name"]: item for item in container["env"]}
        assert env["FIELD_CAPTURE_S3_BUCKET"]["value"] == "ihv-cenic"
        assert env["FIELD_CAPTURE_S3_REGION"]["value"] == "us-west-2"
        assert env["FIELD_CAPTURE_POSTGRES_HOST"]["value"] == "map-postgis"
        assert env["FIELD_CAPTURE_POSTGRES_PORT"]["value"] == "5432"
        assert {
            name: item["valueFrom"]["secretKeyRef"]
            for name, item in env.items()
            if "valueFrom" in item
        } == {
            "FIELD_CAPTURE_S3_ENDPOINT_URL": {
                "name": "s3-credentials",
                "key": "S3_ENDPOINT_URL",
                "optional": True,
            },
            "FIELD_CAPTURE_S3_ACCESS_KEY_ID": {
                "name": "s3-credentials",
                "key": "AWS_ACCESS_KEY_ID",
            },
            "FIELD_CAPTURE_S3_SECRET_ACCESS_KEY": {
                "name": "s3-credentials",
                "key": "AWS_SECRET_ACCESS_KEY",
            },
            "FIELD_CAPTURE_POSTGRES_DATABASE": {
                "name": "map-postgis-credentials",
                "key": "POSTGRES_DB",
            },
            "FIELD_CAPTURE_POSTGRES_USER": {
                "name": "map-postgis-credentials",
                "key": "POSTGRES_USER",
            },
            "FIELD_CAPTURE_POSTGRES_PASSWORD": {
                "name": "map-postgis-credentials",
                "key": "POSTGRES_PASSWORD",
            },
        }
        assert not {"POSTGRES_HOST", "PGPORT", "S3_BUCKET", "AWS_DEFAULT_REGION"} & set(env)
    assert service["spec"]["selector"] == {"app": "map-field-capture-api"}
    assert {document["kind"] for document in documents} == {"Deployment", "Service"}


def test_better_auth_broker_owns_same_origin_sessions_and_jwks() -> None:
    """Better Auth supports CILogon and local accounts while FastAPI verifies JWTs locally."""

    documents = [
        document
        for document in yaml.safe_load_all(Path("map/k8s/better-auth.yaml").read_text())
        if document
    ]
    deployment = next(document for document in documents if document["kind"] == "Deployment")
    service = next(document for document in documents if document["kind"] == "Service")
    auth = Path("map/better_auth/src/auth.js").read_text()
    config = Path("map/better_auth/src/config.js").read_text()
    email = Path("map/better_auth/src/email.js").read_text()
    email_url = Path("map/better_auth/src/email_url.js").read_text()
    server = Path("map/better_auth/src/server.js").read_text()
    migration = Path("map/better_auth/src/migrate.js").read_text()
    dockerfile = Path("map/k8s/Dockerfile.better-auth").read_text()
    package = json.loads(Path("map/better_auth/package.json").read_text())
    verifier = Path("map/field_capture/auth.py").read_text()

    assert deployment["metadata"]["name"] == "map-better-auth"
    assert deployment["spec"]["template"]["spec"]["automountServiceAccountToken"] is False
    assert deployment["spec"]["template"]["spec"]["initContainers"][0]["command"] == [
        "node",
        "src/migrate.js",
    ]
    for container in [
        deployment["spec"]["template"]["spec"]["initContainers"][0],
        deployment["spec"]["template"]["spec"]["containers"][0],
    ]:
        cilogon_secret = next(
            item
            for item in container["env"]
            if item["name"] == "BETTER_AUTH_CILOGON_CLIENT_SECRET"
        )
        assert cilogon_secret["valueFrom"]["secretKeyRef"] == {
            "name": "cilogon-oauth",
            "key": "client-secret",
        }
        assert [item["secretRef"]["name"] for item in container["envFrom"]] == [
            "map-better-auth-runtime",
            "map-better-auth-email",
            "map-postgis-credentials",
        ]
    assert service["spec"]["type"] == "ClusterIP"
    assert 'basePath: "/api/auth"' in auth
    assert 'providerId: "cilogon"' in auth
    assert "emailAndPassword" in auth
    assert "enabled: true" in auth
    assert "minPasswordLength: 8" in auth
    assert "requireEmailVerification: true" in auth
    assert "revokeSessionsOnPasswordReset: true" in auth
    assert "sendResetPassword: sendPasswordResetEmail" in auth
    assert "sendOnSignIn: true" in auth
    assert "sendVerificationEmail," in auth
    assert 'trustedProxies: ["10.0.0.0/8"]' in auth
    assert 'audience: "field-capture-api"' in auth
    assert "BETTER_AUTH_ALLOWED_EMAIL_DOMAINS" in config
    assert "BETTER_AUTH_SMTP_PASSWORD" in config
    assert "BETTER_AUTH_EMAIL_FROM" in config
    assert "must be at least 32 characters" in config
    assert "nodemailer" in package["dependencies"]
    assert 'import { brokerActionUrl } from "./email_url.js"' in email
    assert "repeatedAuthPath" in email_url
    assert "destination.pathname = `${authPath}${destination.pathname}`" in email_url
    assert "verifyTransactionalEmailTransport" in email
    assert "WORKDIR /app" in dockerfile
    assert "RUN npm ci --omit=dev" in dockerfile
    assert 'app.on(["GET", "POST"], "/api/auth/*"' in server
    assert "create schema if not exists auth" in migration
    assert "BetterAuthTokenVerifier" in verifier
    assert 'algorithms=["EdDSA"]' in verifier


def test_canary_manifest_is_gpu_backed_and_has_no_public_ingress() -> None:
    """The Dagster daemon starts the worker and GPU endpoint from durable queue state."""

    documents = [
        document
        for document in yaml.safe_load_all(Path("map/k8s/field-capture-stt.yaml").read_text())
        if document
    ]
    deployments = [document for document in documents if document["kind"] == "Deployment"]
    deployment = next(
        document
        for document in deployments
        if document["metadata"]["name"] == "map-field-capture-stt"
    )
    worker = next(
        document
        for document in deployments
        if document["metadata"]["name"] == "map-field-capture-media-worker"
    )
    service = next(document for document in documents if document["kind"] == "Service")
    container = deployment["spec"]["template"]["spec"]["containers"][0]
    worker_container = worker["spec"]["template"]["spec"]["containers"][0]

    assert {document["kind"] for document in documents} == {
        "Deployment",
        "Service",
    }
    assert deployment["metadata"]["name"] == "map-field-capture-stt"
    assert deployment["spec"]["replicas"] == 0
    assert container["image"] == "__MAP_FIELD_CAPTURE_STT_IMAGE__"
    assert container["resources"]["requests"]["nvidia.com/gpu"] == "1"
    stt_env = {item["name"]: item for item in container["env"]}
    assert stt_env["FIELD_CAPTURE_STT_MODEL"]["value"] == CANARY_QWEN_MODEL
    assert stt_env["NUMBA_DISABLE_JIT"]["value"] == "1"
    assert service["spec"]["type"] == "ClusterIP"
    assert worker["spec"]["replicas"] == 0
    assert worker_container["command"] == ["python", "-m", "map.field_capture.worker"]
    assert [item["secretRef"]["name"] for item in worker_container["envFrom"]] == [
        "map-field-capture-runtime"
    ]
    worker_env = {item["name"]: item for item in worker_container["env"]}
    assert worker_env["FIELD_CAPTURE_S3_BUCKET"]["value"] == "ihv-cenic"
    assert worker_env["FIELD_CAPTURE_POSTGRES_HOST"]["value"] == "map-postgis"
    assert worker_env["FIELD_CAPTURE_S3_ACCESS_KEY_ID"]["valueFrom"]["secretKeyRef"] == {
        "name": "s3-credentials",
        "key": "AWS_ACCESS_KEY_ID",
    }
    assert worker_env["FIELD_CAPTURE_POSTGRES_PASSWORD"]["valueFrom"]["secretKeyRef"] == {
        "name": "map-postgis-credentials",
        "key": "POSTGRES_PASSWORD",
    }
    assert not {"POSTGRES_HOST", "PGPORT", "S3_BUCKET", "AWS_DEFAULT_REGION"} & set(worker_env)
    assert "FIELD_CAPTURE_KEDA_POSTGRES_PASSWORD" not in stt_env


def test_canary_image_installs_only_the_required_nemo_asr_extra() -> None:
    """Avoid NeMo TTS dependencies that need a compiler in the runtime image."""

    dockerfile = Path("map/k8s/Dockerfile.field-capture-stt").read_text(encoding="utf-8")

    assert '"nemo_toolkit[asr] @ git+https://github.com/NVIDIA/NeMo.git"' in dockerfile
    assert '"peft>=0.15.0,<1"' in dockerfile
    assert "nemo_toolkit[asr,tts]" not in dockerfile


def test_field_capture_image_has_only_its_runtime_dependencies() -> None:
    """The independently deployable image contains the API's runtime contracts."""

    dockerfile = Path("map/k8s/Dockerfile.field-capture").read_text()
    api = Path("map/field_capture/api.py").read_text()

    assert '"fastapi>=0.115.0,<1"' in dockerfile
    assert '"PyJWT[crypto]>=2.10.0,<3"' in dockerfile
    assert '"psycopg2-binary>=2.9.9,<3"' in dockerfile
    assert '"boto3>=1.34.0,<2"' in dockerfile
    assert '"requests>=2.32.0,<3"' in dockerfile
    assert '"uvicorn[standard]>=0.30.0,<1"' in dockerfile
    assert 'app.post("/v1/media/presign"' in api
    assert 'app.post("/v1/media/{media_id}/complete"' in api
    assert 'app.get("/healthz"' in api
    assert "openapi_url=None" in api

    stt_dockerfile = Path("map/k8s/Dockerfile.field-capture-stt").read_text()
    stt_server = Path("map/field_capture/stt_server.py").read_text()
    assert "nemo_toolkit[asr] @ git+https://github.com/NVIDIA/NeMo.git" in stt_dockerfile
    assert '"/v1/audio/transcriptions"' in stt_server
    assert "response_model=None" in stt_server
    assert "openapi_url=None" in stt_server


def test_field_capture_images_use_kaniko_tar_and_skopeo_push() -> None:
    """Keep native builds on the established Kaniko-to-tar then Skopeo push path."""

    builder = Path("map/scripts/build_field_capture_image_in_k8s.sh").read_text(
        encoding="utf-8"
    )
    template = Path("splat/k8s/jobs/build-train-image.job.yaml").read_text(encoding="utf-8")
    renderer = Path("splat/scripts/common_manifest_jobs.sh").read_text(encoding="utf-8")

    assert "KANIKO_OUTPUT_ARGS_BLOCK" not in builder
    assert "--skip-push-permission-check" not in builder
    assert "KANIKO_OUTPUT_ARGS_BLOCK" not in renderer
    assert "PUSH_CONTAINER_BLOCK" not in renderer
    assert '"${tmpdir}/context/map/better_auth/node_modules"' in builder
    assert "- --tarPath=/workspace/image.tar" in template
    assert "- --no-push" in template
    assert "name: skopeo-push" in template
    assert "docker-archive:/workspace/image.tar:__DESTINATION_IMAGE__" in template
