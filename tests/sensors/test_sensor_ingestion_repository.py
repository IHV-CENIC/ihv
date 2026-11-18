"""Validate sensor-ingestion storage: schema, connection policy, retries, and writers."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, cast
from uuid import UUID

import pytest

from map.postgres.postgres_runtime import PostgresSettings
from ingestion.sensors import repository as sensor_repository
from ingestion.sensors.contracts import uplink_from_http_event
from ingestion.sensors.event_records import project_event, reconcile_uplink_identities
from ingestion.sensors.repository import SensorRepository
from ingestion.sensors.repository_writes import (
    reuse_existing_deduplication_ids,
    write_event,
    write_events,
    write_uplinks,
)
from ingestion.sensors.schema import initialize_sensor_schema
from tests.support.sensor_ingestion_support import ingestion_settings, uplink_payload


def test_repository_reuses_one_policy_bound_connection_factory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Preserve sensor identity and deadlines across initial connection and reconnect."""

    initial = _RetryConnection(_RetryCursor())
    replacement = _RetryConnection(_RetryCursor())
    connections = iter((initial, replacement))
    connect_calls: list[tuple[PostgresSettings, dict[str, object]]] = []

    def open_connection(settings: PostgresSettings, **kwargs: object) -> _RetryConnection:
        connect_calls.append((settings, kwargs))
        return next(connections)

    monkeypatch.setattr(sensor_repository, "open_postgres_connection", open_connection)
    settings = ingestion_settings().postgres
    repository = SensorRepository.from_settings(
        settings,
        connect_timeout_seconds=7,
        statement_timeout_ms=11_000,
        lock_timeout_ms=6_000,
    )
    initial.closed = 1

    assert "_open_connection" not in SensorRepository.__dict__
    assert repository.connection is replacement
    assert connect_calls == [
        (
            settings,
            {
                "application_name": "ihv-sensor-ingestion",
                "connect_timeout": 7,
                "statement_timeout_ms": 11_000,
                "lock_timeout_ms": 6_000,
            },
        ),
        (
            settings,
            {
                "application_name": "ihv-sensor-ingestion",
                "connect_timeout": 7,
                "statement_timeout_ms": 11_000,
                "lock_timeout_ms": 6_000,
            },
        ),
    ]


class _SchemaCursor:
    def __init__(self) -> None:
        self.queries: list[str] = []

    def execute(self, query: str) -> None:
        self.queries.append(query)


def test_schema_owns_exact_time_and_query_indexes() -> None:
    """Create the nanosecond identity, query indexes, and autovacuum settings in one owner."""

    cursor = _SchemaCursor()

    initialize_sensor_schema(cursor)
    source = "\n".join(cursor.queries).lower()

    assert "create schema if not exists chirpstack" in source
    assert "observed_at_ns bigint not null" in source
    assert "unique (dev_eui, observed_at_ns)" in source
    assert "chirpstack_uplinks_time_idx" in source
    assert "chirpstack_watchdog_heartbeat_received_idx" in source
    assert "where event_type = 'watchdog_heartbeat'" in source
    assert "autovacuum_analyze_scale_factor = 0.01" in source
    assert "autovacuum_analyze_threshold = 1000" in source
    assert "analyze chirpstack.events" not in source
    assert "set local lock_timeout = '1s'" in source
    assert "set local statement_timeout = '30s'" in source
    assert "using gin (sources)" in source
    assert "using gin (object jsonb_path_ops)" in source


class _StatsCursor:
    """Return staged statistics rows and keep every executed query."""

    def __init__(self) -> None:
        self.query = ""
        self.executions: list[tuple[str, object]] = []

    def __enter__(self) -> _StatsCursor:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def execute(self, query: str, parameters: object) -> None:
        self.query = query
        self.executions.append((query, parameters))

    def fetchone(self) -> tuple[Any, ...]:
        if "count(distinct dev_eui)" in self.query:
            return 25, "earliest", "latest"
        return 42, 41


class _StatsConnection:
    """Hand out one statistics cursor and act as its own context manager."""

    closed = False

    def __init__(self) -> None:
        self.stats_cursor = _StatsCursor()

    def cursor(self) -> _StatsCursor:
        return self.stats_cursor

    def __enter__(self) -> _StatsConnection:
        return self

    def __exit__(self, *_args: object) -> None:
        return None


def test_repository_resume_stats_require_influx_provenance() -> None:
    """Count only rows that carry InfluxDB provenance when it reports resume statistics."""

    connection = _StatsConnection()
    repository = SensorRepository(cast(Any, connection))

    assert repository.historical_window_stats("start", "stop") == (42, 41)
    assert "sources @> array['influxdb']::text[]" in connection.stats_cursor.query
    assert connection.stats_cursor.executions[-1][1] == ("start", "stop")
    assert repository.historical_range_metadata("start", "stop") == (
        25,
        "earliest",
        "latest",
    )
    assert "count(distinct dev_eui)" in connection.stats_cursor.query
    assert connection.stats_cursor.executions[-1][1] == ("start", "stop")


def test_repository_historical_readers_share_optional_device_scope() -> None:
    """Apply the same optional device filter to both historical readers."""

    connection = _StatsConnection()
    repository = SensorRepository(cast(Any, connection))

    assert repository.historical_window_stats(
        "start", "stop", device_name="SDI-12-LS-US915-1"
    ) == (42, 41)
    assert repository.historical_range_metadata(
        "start", "stop", device_name="SDI-12-LS-US915-1"
    ) == (25, "earliest", "latest")

    assert len(connection.stats_cursor.executions) == 2
    for query, parameters in connection.stats_cursor.executions:
        assert "where observed_at >= %s and observed_at < %s" in query
        assert "sources @> array['influxdb']::text[]" in query
        assert "and device_name = %s" in query
        assert parameters == ("start", "stop", "SDI-12-LS-US915-1")


class _RetryCursor:
    """Raise one configured failure, then count each later execution."""

    def __init__(self, failure: BaseException | None = None, *, writable: bool = True) -> None:
        self.writable = writable
        self.failure = failure
        self.executions = 0

    def __enter__(self) -> _RetryCursor:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def execute(self, _query: str) -> int:
        self.executions += 1
        if self.failure is not None:
            raise self.failure
        return 42

    def fetchone(self) -> tuple[bool]:
        return (self.writable,)


class _RetryConnection:
    """Hand out one retry cursor and count how often it is closed."""

    def __init__(self, cursor: _RetryCursor) -> None:
        self.closed = 0
        self.retry_cursor = cursor

    def __enter__(self) -> _RetryConnection:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def cursor(self) -> _RetryCursor:
        return self.retry_cursor

    def close(self) -> None:
        self.closed = 1


def test_repository_retries_one_complete_transaction_after_disconnect() -> None:
    """Reconnect and replay the whole transaction once after a dropped connection."""

    import psycopg2

    broken = _RetryConnection(_RetryCursor(psycopg2.OperationalError("disconnected")))
    recovered = _RetryConnection(_RetryCursor())
    reconnects = 0

    def reconnect() -> _RetryConnection:
        nonlocal reconnects
        reconnects += 1
        return recovered

    repository = SensorRepository(cast(Any, broken), _reconnect=reconnect)

    result = repository._run_transaction(lambda cursor: cursor.execute("select 1"))

    assert result == 42
    assert broken.closed == 1
    assert recovered.retry_cursor.executions == 1
    assert reconnects == 1


class _ExistingIdentityCursor:
    """Return staged identity rows and keep the query that asked for them."""

    def __init__(self, rows: list[tuple[str, int, int | None, UUID]]) -> None:
        self.rows = rows
        self.query = ""

    def execute(self, query: str, _parameters: object) -> None:
        self.query = query

    def fetchall(self) -> list[tuple[str, int, int | None, UUID]]:
        return self.rows


def test_raw_event_writer_preserves_live_source_conflict_policy() -> None:
    """Insert the raw event and keep the live-source conflict policy on the write."""

    payload = uplink_payload()
    event = project_event("ack", payload)
    cursor = _ExistingIdentityCursor([])

    write_event(cast(Any, cursor), event)

    assert "insert into chirpstack.events" in cursor.query
    assert "'chirpstack_http' = any(excluded.sources)" in cursor.query
    assert "array_agg(distinct source order by source)" in cursor.query


def test_historical_overlap_reuses_stored_identity_and_preserves_live_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reuse the stored identity for an overlapping historical frame, not its source list."""

    uplink = uplink_from_http_event(uplink_payload())
    live_id = UUID("c9473544-0dc9-4d3d-b23a-6fc868eab1c7")
    historical = replace(uplink, sources=("influxdb", "thingsboard_reconciled"))
    cursor = _ExistingIdentityCursor(
        [(uplink.dev_eui, uplink.observed_at_ns + 112_000_000, uplink.f_cnt, live_id)]
    )

    resolved = reuse_existing_deduplication_ids(cast(Any, cursor), [historical])

    assert resolved[0].deduplication_id == live_id
    assert "observed_at_ns between %s and %s" in cursor.query
    assert "sources" not in cursor.query

    queries: list[str] = []

    def capture_query(
        _cursor: object,
        query: str,
        _rows: object,
        *,
        page_size: int,
    ) -> None:
        assert page_size == 1_000
        queries.append(query)

    monkeypatch.setattr("psycopg2.extras.execute_values", capture_query)
    write_events(None, resolved)
    write_uplinks(None, resolved)

    assert "'chirpstack_http' = any(excluded.sources)" in queries[0]
    assert "tenant_id = coalesce(excluded.tenant_id" in queries[1]
    assert "rx_info = case" in queries[1]
    assert not hasattr(sensor_repository, "_reuse_existing_deduplication_ids")
    assert not hasattr(sensor_repository, "_write_events")
    assert not hasattr(sensor_repository, "_write_uplinks")


def test_historical_overlap_does_not_guess_between_ambiguous_live_frames() -> None:
    """Refuse to pick an identity when two live frames both fall inside the window."""

    uplink = replace(
        uplink_from_http_event(uplink_payload()),
        sources=("influxdb", "thingsboard_reconciled"),
    )
    stored_rows = [
        (
            uplink.dev_eui,
            uplink.observed_at_ns - 100_000_000,
            uplink.f_cnt,
            UUID("c9473544-0dc9-4d3d-b23a-6fc868eab1c7"),
        ),
        (
            uplink.dev_eui,
            uplink.observed_at_ns + 100_000_000,
            uplink.f_cnt,
            UUID("3d440495-2c01-4815-936e-27410c5830d6"),
        ),
    ]

    resolved = reconcile_uplink_identities([uplink], stored_rows)

    assert resolved[0].deduplication_id == uplink.deduplication_id


@pytest.mark.parametrize("readiness", [False, True])
def test_repository_reconnects_from_read_only_database(readiness: bool) -> None:
    """Recover both readiness and a rejected write through one new connection."""

    from psycopg2.errors import ReadOnlySqlTransaction

    stale = _RetryConnection(
        _RetryCursor(
            None if readiness else ReadOnlySqlTransaction("read only"), writable=False
        )
    )
    writer = _RetryConnection(_RetryCursor())
    calls = []

    def reconnect() -> _RetryConnection:
        calls.append(True)
        return writer

    repository = SensorRepository(stale, _reconnect=reconnect)
    if readiness:
        repository.ping()
    else:
        assert repository._run_transaction(lambda cursor: cursor.execute("insert")) == 42
    assert calls == [True]
    assert stale.closed == 1
    assert writer.retry_cursor.executions == 1


@pytest.mark.parametrize("can_reconnect", [False, True])
def test_readiness_fails_when_no_writer_is_available(can_reconnect: bool) -> None:
    """Bound retries when both the initial and replacement connections are read-only."""

    from psycopg2.errors import ReadOnlySqlTransaction

    stale = _RetryConnection(_RetryCursor(writable=False))
    replacement = _RetryConnection(_RetryCursor(writable=False))
    calls = []

    def reconnect() -> _RetryConnection:
        calls.append(True)
        return replacement

    repository = SensorRepository(stale, _reconnect=reconnect if can_reconnect else None)
    with pytest.raises(ReadOnlySqlTransaction):
        repository.ping()
    assert calls == ([True] if can_reconnect else [])
    assert stale.retry_cursor.executions == 1
    assert replacement.retry_cursor.executions == int(can_reconnect)


def test_repository_does_not_retry_unrelated_database_errors() -> None:
    """Preserve permission failures instead of treating every SQL error as a failover."""

    from psycopg2.errors import InsufficientPrivilege

    broken = _RetryConnection(_RetryCursor(InsufficientPrivilege("permission denied")))
    replacement = _RetryConnection(_RetryCursor())
    repository = SensorRepository(broken, _reconnect=lambda: replacement)
    with pytest.raises(InsufficientPrivilege):
        repository._run_transaction(lambda cursor: cursor.execute("insert"))
    assert broken.closed == 0
    assert replacement.retry_cursor.executions == 0


@pytest.mark.parametrize("bulk", [False, True])
def test_event_writers_preserve_payload_copy_boundary(
    monkeypatch: pytest.MonkeyPatch, bulk: bool
) -> None:
    """Keep raw writes on a shallow copy and bulk writes on the projected payload."""
    rows: list[tuple[Any, ...]] = []
    payload = uplink_payload()

    class Cursor:
        """Capture raw SQL values for payload identity checks."""

        def execute(self, _query: str, values: tuple[Any, ...]) -> None:
            """Retain the adapter before SQL serialization."""
            rows.append(values)

    if bulk:
        uplink = uplink_from_http_event(payload)
        payload = cast(dict[str, Any], uplink.raw_event)

        def capture(
            _cursor: object, _query: str, values: list[tuple[Any, ...]], **_options: object
        ) -> None:
            """Retain bulk adapters before SQL serialization."""
            rows.extend(values)

        monkeypatch.setattr("psycopg2.extras.execute_values", capture)
        write_events(Cursor(), [uplink])
    else:
        write_event(Cursor(), project_event("ack", payload))

    adapted = rows[0][7].adapted
    assert (adapted is payload) == bulk
    assert adapted["object"] is payload["object"]
    payload["late_field"] = "late change"
    assert ("late_field" in adapted) == bulk
