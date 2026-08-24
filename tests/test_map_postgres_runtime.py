"""Regression coverage for shared map PostgreSQL repository lifecycle helpers."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from map.postgres_runtime import initialize_repository, open_postgres_connection


class Repository:
    """Record initialization and closure for lifecycle tests."""

    def __init__(self, *, failure: Exception | None = None) -> None:
        self.failure = failure
        self.calls: list[str] = []

    def initialize(self) -> None:
        """Record initialization and raise the configured failure when present."""

        self.calls.append("initialize")
        if self.failure is not None:
            raise self.failure

    def close(self) -> None:
        """Record connection closure."""

        self.calls.append("close")


def test_open_postgres_connection_applies_optional_runtime_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Retain sensor-ingestion observability and timeout on the shared transport."""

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
    settings = SimpleNamespace(
        host="map-postgis",
        port=5432,
        database="ihv-cenic",
        user="ihv-cenic",
        password="secret",
    )

    result = open_postgres_connection(
        settings,
        application_name="ihv-sensor-ingestion",
        connect_timeout=20,
    )

    assert result is connection
    assert connect_calls == [
        {
            "host": "map-postgis",
            "port": 5432,
            "dbname": "ihv-cenic",
            "user": "ihv-cenic",
            "password": "secret",
            "application_name": "ihv-sensor-ingestion",
            "connect_timeout": 20,
        }
    ]
    assert register_calls == [connection]


def test_initialize_repository_closes_after_success() -> None:
    """Release the process-owned connection after schema initialization."""

    repository = Repository()

    initialize_repository(repository)

    assert repository.calls == ["initialize", "close"]


def test_initialize_repository_closes_before_propagating_failure() -> None:
    """Retain init-container failure behavior without leaking its connection."""

    repository = Repository(failure=RuntimeError("schema rejected"))

    with pytest.raises(RuntimeError, match="schema rejected"):
        initialize_repository(repository)

    assert repository.calls == ["initialize", "close"]
