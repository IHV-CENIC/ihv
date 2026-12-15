"""Field Capture GET requests after the process database connection drops."""

from __future__ import annotations

import logging
from typing import Any

import psycopg2
import psycopg2.extensions
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.types import Receive, Scope, Send

from map.field_capture.api.app import create_app
from map.field_capture.api.read_retry import ReadRetryAfterConnectionDrop
from map.field_capture.persistence.repository import FieldCaptureRepository
from tests.support.field_capture_settings_test_support import field_capture_settings_values
from tests.support.postgres_test_support import install_recording_psycopg_modules


# psycopg2 sets connection.closed to 0 for an open connection, to 1 after close(), and to
# 2 for a lost one.
_OPEN = 0
_CLOSED = 1
_BROKEN = 2


def _dropped() -> psycopg2.OperationalError:
    """Return a new copy of the error that the dropped production connection raised."""

    return psycopg2.OperationalError("SSL connection has been closed unexpectedly")


class Cursor:
    """Send each query to the owning connection."""

    def __init__(self, connection: Connection) -> None:
        self.connection = connection

    def __enter__(self) -> Cursor:
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def execute(self, *_: object) -> None:
        self.connection.run_query()

    def fetchall(self) -> list[object]:
        return []


class Connection:
    """Model a psycopg2 connection whose queries fail with a set error.

    Like psycopg2, a connection that lost its server reports itself closed after the failed
    query, and its transaction exit then raises ``InterfaceError`` on rollback.
    """

    def __init__(
        self, failure: Exception | None = None, *, closed_after_failure: int = _BROKEN
    ) -> None:
        self.closed = _OPEN
        self.failure = failure
        self.closed_after_failure = closed_after_failure
        self.executions = 0
        self.close_calls = 0

    def __enter__(self) -> Connection:
        return self

    def __exit__(self, error_type: object, *_: object) -> None:
        if error_type is not None and self.closed:
            raise psycopg2.InterfaceError("connection already closed")

    def cursor(self) -> Cursor:
        return Cursor(self)

    def run_query(self) -> None:
        self.executions += 1
        if self.failure is not None:
            self.closed = self.closed_after_failure
            raise self.failure

    def close(self) -> None:
        self.closed = _CLOSED
        self.close_calls += 1


def _api(monkeypatch: pytest.MonkeyPatch, *connections: Connection) -> tuple[TestClient, Any]:
    """Create the production API with scripted database connections."""

    for name, value in field_capture_settings_values().items():
        monkeypatch.setenv(name, value)
    harness = install_recording_psycopg_modules(monkeypatch, *connections)
    return TestClient(create_app(), raise_server_exceptions=False), harness


def _client(repository: FieldCaptureRepository) -> TestClient:
    """Serve the public scout event query at POST /write and GET /read behind the middleware.

    The middleware selects a second run by the HTTP method alone, so a POST route that only
    reads can stand in for a write.
    """

    app = FastAPI()

    def list_events() -> list[object]:
        return list(repository.scout_event_queries.list_public_scout_events())

    app.add_api_route("/write", list_events, methods=["POST"])
    app.add_api_route("/read", list_events, methods=["GET"])
    app.add_middleware(ReadRetryAfterConnectionDrop, repository=repository)
    return TestClient(app, raise_server_exceptions=False)


def test_public_read_runs_again_after_the_idle_connection_drops(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """The first read after a primary restart gets a new connection instead of a 500."""

    dropped, replacement = Connection(_dropped()), Connection()
    client, harness = _api(monkeypatch, dropped, replacement)

    with caplog.at_level(logging.WARNING, logger="map.field_capture.api.read_retry"):
        response = client.get("/v1/public/scout/events")

    assert response.status_code == 200
    assert response.json() == {"events": []}
    assert (dropped.executions, replacement.executions) == (1, 1)
    assert len(harness.connect_calls) == 2
    assert [record.getMessage() for record in caplog.records] == [
        "Running GET /v1/public/scout/events again after its database connection dropped: "
        "OperationalError('SSL connection has been closed unexpectedly')"
    ]


def test_read_runs_again_when_another_request_replaced_its_dropped_connection() -> None:
    """A read runs again when another request found the drop and replaced its connection."""

    dropped, replacement = Connection(_dropped()), Connection()
    repository = FieldCaptureRepository(dropped, _reconnect=lambda: replacement)
    app = FastAPI()
    runs = 0

    @app.get("/read")
    def read() -> list[object]:
        nonlocal runs
        runs += 1
        queries = repository.scout_event_queries
        if runs == 1:
            # Another request finds the drop first and gets the replacement connection.
            dropped.closed = _BROKEN
            assert repository.connection is replacement
        return list(queries.list_public_scout_events())

    app.add_middleware(ReadRetryAfterConnectionDrop, repository=repository)

    response = TestClient(app, raise_server_exceptions=False).get("/read")

    assert response.status_code == 200
    assert runs == 2
    assert (dropped.executions, replacement.executions) == (1, 1)


def test_read_that_fails_on_an_open_connection_does_not_run_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A statement timeout leaves the connection open, so the primary gets no second query."""

    timeout = psycopg2.extensions.QueryCanceledError("canceling statement due to timeout")
    timed_out = Connection(timeout, closed_after_failure=_OPEN)
    client, harness = _api(monkeypatch, timed_out)

    response = client.get("/v1/public/scout/events")

    assert response.status_code == 500
    assert timed_out.executions == 1
    assert len(harness.connect_calls) == 1


def test_read_that_times_out_on_the_replacement_connection_does_not_run_again() -> None:
    """A timeout on a replacement connection that the read opened itself makes no second run.

    A write that found the drop leaves the connection closed. So the next read opens the
    replacement connection itself, and a statement timeout on that open connection does not
    make the read run again.
    """

    timeout = psycopg2.extensions.QueryCanceledError("canceling statement due to timeout")
    dropped = Connection(_dropped())
    timed_out = Connection(timeout, closed_after_failure=_OPEN)
    client = _client(FieldCaptureRepository(dropped, _reconnect=lambda: timed_out))

    assert client.post("/write").status_code == 500
    assert client.get("/read").status_code == 500
    assert (dropped.executions, timed_out.executions) == (1, 1)


def test_write_does_not_run_again_after_the_connection_drops() -> None:
    """A dropped commit can leave the result of a write unknown, so only GET runs again."""

    dropped, replacement = Connection(_dropped()), Connection()
    client = _client(FieldCaptureRepository(dropped, _reconnect=lambda: replacement))

    assert client.post("/write").status_code == 500
    assert (dropped.executions, replacement.executions) == (1, 0)


def test_read_whose_response_started_does_not_run_again() -> None:
    """A client that already got response headers cannot get a second response."""

    dropped = Connection(_dropped())
    repository = FieldCaptureRepository(dropped, _reconnect=Connection)
    calls = 0

    async def streaming_app(scope: Scope, receive: Receive, send: Send) -> None:
        nonlocal calls
        calls += 1
        await send({"type": "http.response.start", "status": 200, "headers": []})
        repository.scout_event_queries.list_public_scout_events()

    client = TestClient(ReadRetryAfterConnectionDrop(streaming_app, repository=repository))

    with pytest.raises(psycopg2.InterfaceError, match="connection already closed"):
        client.get("/stream")
    assert calls == 1


def test_api_closes_its_connection_when_it_stops(monkeypatch: pytest.MonkeyPatch) -> None:
    """The lifespan handler closes the process database connection at shutdown."""

    connection = Connection()
    client, _ = _api(monkeypatch, connection)

    with client:
        assert client.get("/healthz").json() == {"status": "ok"}
        assert connection.close_calls == 0

    assert connection.close_calls == 1
