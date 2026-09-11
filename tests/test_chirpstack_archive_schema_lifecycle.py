"""Keep schema changes out of recurring archive replay and health checks."""

from unittest.mock import Mock

from sensors.chirpstack.local_archive import replay, schema, status


def test_replay_batches_do_not_repeat_schema_changes(monkeypatch):
    """Recurring batches must not acquire schema locks while ingestion writes."""
    initialize = Mock()
    monkeypatch.setattr(schema, "initialize_archive_database", initialize)
    settings = replay.ReplaySettings.from_env(
        {
            "ARCHIVE_POSTGRES_DSN": "postgresql://archive",
            "CHIRPSTACK_CORE_POSTGRES_DSN": "postgresql://core",
        }
    )
    delivery = Mock()
    delivery.summary.return_value = {}
    integrations = Mock()
    integrations.snapshot_integrations.return_value = 1
    replay.run_once(settings, delivery, integrations)
    replay.run_once(settings, delivery, integrations)
    initialize.assert_not_called()


def test_health_check_only_reads_existing_schema(monkeypatch):
    """A health probe must not run migrations or indexes alongside archive writes."""
    monkeypatch.setenv("ARCHIVE_POSTGRES_DSN", "postgresql://archive")
    repository = Mock()
    repository.summary.return_value = {"pending": 0}
    monkeypatch.setattr(status, "ArchiveDeliveryRepository", lambda dsn: repository)
    initialize = Mock()
    monkeypatch.setattr(status, "initialize_archive_database", initialize, raising=False)
    assert status.main() == 0
    initialize.assert_not_called()


def test_replay_initializes_schema_before_its_first_batch(monkeypatch):
    """Startup owns schema preparation before a one-shot replay batch."""
    monkeypatch.setenv("ARCHIVE_POSTGRES_DSN", "postgresql://archive")
    monkeypatch.setenv("CHIRPSTACK_CORE_POSTGRES_DSN", "postgresql://core")
    monkeypatch.setattr(replay.signal, "signal", Mock())
    monkeypatch.setattr("sys.argv", ["replay", "--once"])
    events = []
    monkeypatch.setattr(
        schema, "initialize_archive_database", lambda dsn: events.append("schema")
    )
    monkeypatch.setattr(replay, "run_once", lambda *args: events.append("batch") or {})
    assert replay.main() == 0
    assert events == ["schema", "batch"]


def test_schema_deadlock_rolls_back_and_retries_with_a_fresh_connection(monkeypatch):
    """A deadlock retry must close the aborted transaction before reopening."""
    from unittest.mock import MagicMock
    from psycopg2.errors import DeadlockDetected
    from sensors.chirpstack.local_archive import postgres_connection

    connections = [MagicMock(), MagicMock()]
    initialize = Mock(side_effect=[DeadlockDetected("deadlock"), None])
    monkeypatch.setattr(schema, "initialize_archive_schema", initialize)
    monkeypatch.setattr(schema.time, "sleep", Mock())
    monkeypatch.setattr(
        postgres_connection, "open_postgres_connection", Mock(side_effect=connections)
    )
    schema.initialize_archive_database("postgresql://archive")
    assert initialize.call_count == 2
    assert connections[0].__exit__.call_args.args[0] is DeadlockDetected
    assert connections[1].__exit__.call_args.args[0] is None
    for connection in connections:
        connection.close.assert_called_once()


def test_schema_deadlock_retries_are_bounded(monkeypatch):
    """Persistent database contention must still fail after three rolled-back attempts."""
    from unittest.mock import MagicMock
    import pytest
    from psycopg2.errors import DeadlockDetected
    from sensors.chirpstack.local_archive import postgres_connection

    connections = [MagicMock() for _ in range(3)]
    initialize = Mock(side_effect=DeadlockDetected("deadlock"))
    monkeypatch.setattr(schema, "initialize_archive_schema", initialize)
    monkeypatch.setattr(schema.time, "sleep", Mock())
    monkeypatch.setattr(
        postgres_connection, "open_postgres_connection", Mock(side_effect=connections)
    )
    with pytest.raises(DeadlockDetected):
        schema.initialize_archive_database("postgresql://archive")
    assert initialize.call_count == 3
    for connection in connections:
        connection.close.assert_called_once()
