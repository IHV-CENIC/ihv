"""Regression coverage for shared map PostgreSQL repository lifecycle helpers."""

from __future__ import annotations

from pathlib import Path
from threading import Lock
from types import SimpleNamespace

import pytest

from map import postgres_runtime
from map.field_capture import settings as field_capture_settings
from map.postgres_runtime import (
    PostgresSettings,
    ReconnectablePostgresRepository,
    initialize_repository,
    initialize_repository_from_environment,
    open_postgres_connection,
    postgres_settings_from_environment,
)
from map.sensor_ingestion import settings as sensor_ingestion_settings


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


class Connection:
    """Expose psycopg-compatible closed state for shared lifecycle tests."""

    def __init__(self) -> None:
        self.closed = 0
        self.close_calls = 0

    def close(self) -> None:
        """Record one connection close."""

        self.closed = 1
        self.close_calls += 1


def test_postgres_runtime_has_the_only_public_map_connection_settings() -> None:
    """Keep service settings modules off the retired duplicate record surfaces."""

    assert postgres_runtime.__all__ == [
        "PostgresSettings",
        "ReconnectablePostgresRepository",
        "initialize_repository",
        "initialize_repository_from_environment",
        "open_postgres_connection",
        "postgres_settings_from_environment",
    ]
    assert "PostgresSettings" not in field_capture_settings.__dict__
    assert "PostgresSettings" not in sensor_ingestion_settings.__dict__
    assert sensor_ingestion_settings.__all__ == [
        "ConfigurationError",
        "SensorIngestionSettings",
    ]


def test_reconnectable_repository_replaces_and_closes_one_connection() -> None:
    """Share locked closed-connection replacement without service-specific policy."""

    initial = Connection()
    replacement = Connection()
    reconnect_calls = 0

    def reconnect() -> Connection:
        nonlocal reconnect_calls
        reconnect_calls += 1
        return replacement

    repository = ReconnectablePostgresRepository()
    repository._connection = initial
    repository._reconnect = reconnect
    repository._lock = Lock()

    assert repository.connection is initial
    initial.closed = 1
    assert repository.connection is replacement
    assert reconnect_calls == 1

    repository.close()
    repository.close()
    assert replacement.close_calls == 1


def test_postgres_settings_decode_one_prefixed_service_contract() -> None:
    """Share field decoding while preserving caller-selected prefixes and errors."""

    class ConfigurationError(ValueError):
        """Represent one service's public configuration failure."""

    values = {
        "MAP_TEST_POSTGRES_HOST": "map-postgis",
        "MAP_TEST_POSTGRES_PORT": "6543",
        "MAP_TEST_POSTGRES_DATABASE": "ihv-cenic",
        "MAP_TEST_POSTGRES_USER": "ihv-cenic",
        "MAP_TEST_POSTGRES_PASSWORD": "secret",
    }

    assert postgres_settings_from_environment(
        "MAP_TEST_POSTGRES",
        values,
        error_type=ConfigurationError,
    ) == PostgresSettings(
        host="map-postgis",
        port=6543,
        database="ihv-cenic",
        user="ihv-cenic",
        password="secret",
    )

    default_port_values = dict(values)
    default_port_values.pop("MAP_TEST_POSTGRES_PORT")
    assert (
        postgres_settings_from_environment(
            "MAP_TEST_POSTGRES",
            default_port_values,
            error_type=ConfigurationError,
        ).port
        == 5432
    )

    invalid_port_values = {**values, "MAP_TEST_POSTGRES_PORT": "invalid"}
    with pytest.raises(
        ConfigurationError,
        match="MAP_TEST_POSTGRES_PORT must be an integer",
    ):
        postgres_settings_from_environment(
            "MAP_TEST_POSTGRES",
            invalid_port_values,
            error_type=ConfigurationError,
        )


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
    settings = PostgresSettings(
        host="map-postgis",
        port=5432,
        database="ihv-cenic",
        user="ihv-cenic",
        password="secret",
    )

    result = open_postgres_connection(
        settings,
        application_name="ihv-sensor-ingestion",
        connect_timeout=5,
        statement_timeout_ms=10_000,
        lock_timeout_ms=5_000,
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
            "connect_timeout": 5,
            "options": "-c statement_timeout=10000 -c lock_timeout=5000",
        }
    ]
    assert register_calls == [connection]


@pytest.mark.parametrize("timeout_name", ["statement_timeout_ms", "lock_timeout_ms"])
def test_open_postgres_connection_rejects_nonpositive_operation_timeout(
    timeout_name: str,
) -> None:
    """Never allow an explicit operation deadline to disable its bound."""

    settings = PostgresSettings(
        host="map-postgis",
        port=5432,
        database="ihv-cenic",
        user="ihv-cenic",
        password="secret",
    )

    with pytest.raises(ValueError, match="timeout must be positive"):
        open_postgres_connection(settings, **{timeout_name: 0})


def test_initialize_repository_closes_after_success() -> None:
    """Release the process-owned connection after schema initialization."""

    repository = Repository()

    initialize_repository(repository)

    assert repository.calls == ["initialize", "close"]


def test_environment_bootstrap_constructs_initializes_and_closes_repository() -> None:
    """Select nested service settings before using the shared repository lifecycle."""

    postgres_settings = object()
    service_settings = SimpleNamespace(postgres=postgres_settings)
    repository = Repository()
    constructed_with: list[object] = []

    def repository_factory(settings: object) -> Repository:
        constructed_with.append(settings)
        return repository

    initialize_repository_from_environment(
        settings_factory=lambda: service_settings,
        repository_factory=repository_factory,
    )

    assert constructed_with == [postgres_settings]
    assert repository.calls == ["initialize", "close"]


def test_initialize_repository_closes_before_propagating_failure() -> None:
    """Retain init-container failure behavior without leaking its connection."""

    repository = Repository(failure=RuntimeError("schema rejected"))

    with pytest.raises(RuntimeError, match="schema rejected"):
        initialize_repository(repository)

    assert repository.calls == ["initialize", "close"]


def test_service_migrations_use_the_shared_environment_bootstrap() -> None:
    """Keep both init modules as direct entrypoints without duplicated ``main`` flows."""

    entrypoints = {
        Path("map/field_capture/migrate.py"): (
            "settings_factory=lambda: FieldCaptureSettings.from_env()",
            "repository_factory=FieldCaptureRepository.from_settings",
        ),
        Path("map/sensor_ingestion/migrate.py"): (
            "settings_factory=lambda: SensorIngestionSettings.from_env()",
            "repository_factory=SensorRepository.from_settings",
        ),
    }
    for path, direct_factories in entrypoints.items():
        source = path.read_text(encoding="utf-8")
        assert "def main(" not in source
        assert "initialize_repository_from_environment(" in source
        assert all(factory in source for factory in direct_factories)
