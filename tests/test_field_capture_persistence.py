"""Field Capture persistence ownership and transaction regressions."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

import map.field_capture.persistence as field_capture_persistence
from field_capture_settings_test_support import field_capture_settings_values
from map.field_capture.media_jobs import MediaJobRepository, MediaProcessingJob
from map.field_capture.persistence import FieldCaptureNotFoundError, json_adapter
from map.field_capture.repository import FieldCaptureRepository
from map.field_capture.scout_event_queries import (
    ScoutEventQueryRepository,
    _scout_event_filter_terms,
)
from map.field_capture.scout_routes import ScoutRouteRepository
from map.field_capture.settings import FieldCaptureSettings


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
    assert "_require_owned_session" not in ScoutRouteRepository.__dict__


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
        FieldCaptureSettings.from_env(field_capture_settings_values()).postgres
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
        FieldCaptureSettings.from_env(field_capture_settings_values()).postgres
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
