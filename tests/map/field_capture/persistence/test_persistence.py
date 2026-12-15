"""Field Capture persistence ownership and transaction regressions."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from uuid import uuid4

import pytest

import map.field_capture.persistence.media_jobs as media_jobs_module
import map.field_capture.persistence.ownership as field_capture_persistence
from map.field_capture.persistence.media_job_projection import MediaProcessingJob
from map.field_capture.persistence.media_jobs import MediaJobRepository
from map.field_capture.persistence.ownership import FieldCaptureNotFoundError
from map.field_capture.persistence.repository import FieldCaptureRepository
from map.field_capture.persistence.scout_event_queries import (
    ScoutEventQueryRepository,
    _scout_event_filter_terms,
)
from map.field_capture.persistence.scout_routes import ScoutRouteRepository
from map.field_capture.settings import FieldCaptureSettings

from tests.support.field_capture_settings_test_support import field_capture_settings_values
from tests.support.postgres_test_support import (
    RecordingConnection,
    install_recording_psycopg_modules,
)


def test_shared_ownership_predicate_preserves_private_authorization_contracts() -> None:
    """Authorize aggregate and Scout persistence through one direct database boundary."""

    session_id = uuid4()
    event_id = uuid4()
    owner_id = "user_123"
    connection = RecordingConnection(fetchone_results=[(1,), (1,)])

    field_capture_persistence.require_owned_record(
        connection, "gis", session_id, owner_id, kind="session"
    )
    field_capture_persistence.require_owned_record(
        connection, "gis", event_id, owner_id, kind="event"
    )

    assert connection.executed == [
        (
            "select 1 from gis.field_capture_sessions where session_id = %s and owner_id = %s",
            (session_id, owner_id),
        ),
        (
            "select 1 from gis.field_capture_events where event_id = %s "
            "and owner_id = %s and deleted_at is null",
            (event_id, owner_id),
        ),
    ]

    with pytest.raises(FieldCaptureNotFoundError, match=str(session_id)):
        field_capture_persistence.require_owned_record(
            RecordingConnection(),
            "gis",
            session_id,
            owner_id,
            kind="session",
        )

    assert set(field_capture_persistence.__all__) == {
        "FieldCaptureNotFoundError",
        "FieldCaptureRevisionConflictError",
        "require_owned_record",
    }
    assert "require_owned_session" not in field_capture_persistence.__dict__
    assert "require_owned_event" not in field_capture_persistence.__dict__
    assert "_require_owned_session" not in FieldCaptureRepository.__dict__
    assert "_require_owned_parent" not in FieldCaptureRepository.__dict__
    assert "_require_owned_session" not in ScoutRouteRepository.__dict__
    connection.assert_drained()


def test_repository_connection_registers_psycopg_uuid_adaptation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """All session, event, and media UUID parameters must be writable through psycopg2."""

    connection = object()
    harness = install_recording_psycopg_modules(monkeypatch, connection)

    repository = FieldCaptureRepository.from_settings(
        FieldCaptureSettings.from_env(field_capture_settings_values()).postgres
    )

    assert repository.connection is connection
    assert harness.register_calls == [connection]
    assert harness.connect_calls == [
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
    harness = install_recording_psycopg_modules(
        monkeypatch,
        initial_connection,
        replacement_connection,
    )

    repository = FieldCaptureRepository.from_settings(
        FieldCaptureSettings.from_env(field_capture_settings_values()).postgres
    )
    initial_connection.closed = 1

    assert "_open_connection" not in FieldCaptureRepository.__dict__
    assert repository.connection is replacement_connection
    assert harness.register_calls == [initial_connection, replacement_connection]


def test_public_scout_queries_complete_their_database_transaction() -> None:
    """Keep public reads from holding a relation lock across unrelated requests."""

    connection = RecordingConnection()
    repository = FieldCaptureRepository(connection)

    assert repository.scout_event_queries.list_public_scout_events() == []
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

    date_from = datetime.fromisoformat("2026-07-19T12:00:00+00:00")
    connection = RecordingConnection()
    repository = FieldCaptureRepository(connection)

    assert isinstance(repository.scout_event_queries, ScoutEventQueryRepository)
    assert isinstance(repository.scout_routes, ScoutRouteRepository)
    assert (
        repository.scout_event_queries.list_scout_events(
            "owner_123", date_from=date_from, event_type="scout_observation"
        )
        == []
    )
    assert (
        repository.scout_event_queries.list_public_scout_events(
            date_from=date_from, event_type="scout_observation", user="public_scout"
        )
        == []
    )

    private_query, private_parameters = connection.executed[0]
    public_query, public_parameters = connection.executed[1]
    assert (
        "where event.owner_id = %s and event.deleted_at is null and event.observed_at >= %s"
        in private_query
    )
    assert private_parameters == ["owner_123", date_from, "scout_observation"]
    assert (
        "where event.visibility = 'public' and event.deleted_at is null "
        "and event.observed_at >= %s" in public_query
    )
    assert public_parameters == [date_from, "scout_observation", "public_scout"]


def test_media_job_owner_retains_atomic_claim_sql_and_repository_binds_it() -> None:
    """Keep queue persistence direct while the aggregate supplies its live connection."""

    job_id = uuid4()
    media_id = uuid4()
    connection = RecordingConnection(
        fetchone_results=[
            (
                job_id,
                media_id,
                "ihv-cenic",
                "IHV/SCOUT/user/session/media/audio.webm",
                "audio",
                "audio/webm",
                42,
            )
        ]
    )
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
    assert "for update skip locked" in connection.executed[0][0]

    repository_source = Path("map/field_capture/persistence/repository.py").read_text(
        encoding="utf-8"
    )
    media_job_source = Path("map/field_capture/persistence/media_jobs.py").read_text(
        encoding="utf-8"
    )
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
    assert media_jobs_module.__all__ == ["MediaJobRepository"]
    assert not hasattr(media_jobs_module, "MediaProcessingJob")
    assert not hasattr(media_jobs_module, "media_processing_job_from_database_row")
    assert "class MediaProcessingJob" not in media_job_source
    assert "media_job_projection import MediaProcessingJob" in worker_source
    assert ".media_jobs.claim_next_media_job" in worker_source
    assert ".media_jobs.queue_media_processing" in Path(
        "map/field_capture/media_service.py"
    ).read_text(encoding="utf-8")
    connection.assert_drained()
