"""Check sensor migration transactions, exclusive ownership, and read-only startup."""

from __future__ import annotations

from typing import Any

import pytest

from ingestion.sensors.migrate import migrate_sensor_schema
from ingestion.sensors.schema import check_sensor_schema


class _Connection:
    """Record transaction boundaries and simulate one selected SQL failure."""

    def __init__(self, *, lock_available: bool = True, failure: str = "") -> None:
        self.lock_available = lock_available
        self.failure = failure
        self.events: list[tuple[str, Any]] = []
        self.closed = False

    def __enter__(self) -> _Connection:
        self.events.append(("begin", None))
        return self

    def __exit__(self, error: object, *_args: object) -> None:
        self.events.append(("rollback" if error else "commit", None))

    def cursor(self) -> _Cursor:
        return _Cursor(self)

    def close(self) -> None:
        self.closed = True


class _Cursor:
    """Record SQL on the current transaction without owning its commit."""

    def __init__(self, connection: _Connection) -> None:
        self.connection = connection

    def __enter__(self) -> _Cursor:
        return self

    def __exit__(self, *_args: object) -> None:
        pass

    def execute(self, query: str, parameters: object = None) -> None:
        self.connection.events.append(("sql", query.strip()))
        if self.connection.failure and self.connection.failure in query:
            raise RuntimeError("SQL failure")

    def fetchone(self) -> tuple[bool]:
        return (self.connection.lock_available,)


def test_migration_commits_ddl_before_statistics_refresh() -> None:
    """Release DDL locks before ANALYZE and close the session lock afterward."""

    connection = _Connection()
    migrate_sensor_schema(connection)
    events = connection.events
    analysis = events.index(("sql", "analyze chirpstack.events"))
    last_ddl = max(
        i
        for i, event in enumerate(events)
        if event[0] == "sql" and event[1].startswith("alter table")
    )
    assert ("commit", None) in events[last_ddl:analysis]
    assert events.count(("commit", None)) == 3
    assert ("sql", "set local statement_timeout = '300s'") in events[last_ddl:analysis]
    assert connection.closed


def test_concurrent_migration_fails_before_any_ddl() -> None:
    """Reject a second migration before it can queue a conflicting relation lock."""

    connection = _Connection(lock_available=False)
    with pytest.raises(RuntimeError, match="another sensor schema migration"):
        migrate_sensor_schema(connection)
    assert not any(event[0] == "sql" and "create " in event[1] for event in connection.events)
    assert connection.closed


@pytest.mark.parametrize(
    "failure,commits", [("create schema", 1), ("analyze chirpstack.events", 2)]
)
def test_migration_failure_releases_session_and_preserves_committed_stages(
    failure: str, commits: int
) -> None:
    """Rollback only the failing stage and always release the migration session."""

    connection = _Connection(failure=failure)
    with pytest.raises(RuntimeError, match="SQL failure"):
        migrate_sensor_schema(connection)
    assert connection.events.count(("commit", None)) == commits
    assert connection.events.count(("rollback", None)) == 1
    assert connection.closed


def test_startup_checks_only_read_runtime_columns() -> None:
    """Startup checks must not repeat schema DDL or statistics refresh."""

    connection = _Connection()
    check_sensor_schema(connection.cursor())
    queries = [value for kind, value in connection.events if kind == "sql"]
    assert len(queries) == 2
    assert all(query.startswith("select ") and query.endswith("limit 0") for query in queries)
    assert "chirpstack.events" in queries[0]
    assert "chirpstack.uplinks" in queries[1]


@pytest.mark.parametrize("pod_uid", [None, "1757f2e6-9fbe-42e2-9d45-4fdd0c1d9a00", ""])
def test_migration_entrypoint_uses_the_pod_identity(monkeypatch, pod_uid):
    """Use the Pod UID tag, preserve local invocation, and reject empty configured identity."""
    from types import SimpleNamespace
    from ingestion.sensors import migrate
    from ingestion.sensors.migration_sessions import migration_session_name

    settings = SimpleNamespace(postgres=object(), postgres_connect_timeout_seconds=10)
    monkeypatch.setattr(migrate.SensorIngestionSettings, "from_env", lambda: settings)
    if pod_uid is None:
        monkeypatch.delenv("SENSOR_INGESTION_MIGRATION_POD_UID", raising=False)
    else:
        monkeypatch.setenv("SENSOR_INGESTION_MIGRATION_POD_UID", pod_uid)
    calls = []
    connection = object()

    def open_connection(*_args, **kwargs):
        calls.append(kwargs)
        return connection

    monkeypatch.setattr(migrate, "open_postgres_connection", open_connection)
    migrated = []
    monkeypatch.setattr(migrate, "migrate_sensor_schema", migrated.append)
    if pod_uid == "":
        with pytest.raises(ValueError):
            migrate.main()
        assert not calls and not migrated
    else:
        migrate.main()
        expected = (
            migration_session_name(pod_uid) if pod_uid else "ihv-sensor-schema-migration"
        )
        assert calls[0]["application_name"] == expected
        assert migrated == [connection]
