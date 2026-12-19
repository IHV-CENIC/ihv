"""Read the map PostgreSQL settings from the environment that our Jobs set."""

from __future__ import annotations

from pathlib import Path

import pytest

from common.postgres.runtime import PostgresSettings
from sensors.reconciliation.sensor_store.connections import map_postgres_settings

_VARIABLES = (
    "POSTGRES_HOST",
    "POSTGRES_PORT",
    "POSTGRES_DB",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "POSTGRES_PASSWORD_FILE",
)


@pytest.fixture(autouse=True)
def _clear_postgres_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Start each test with no ``POSTGRES_*`` variable from the caller's shell."""

    for name in _VARIABLES:
        monkeypatch.delenv(name, raising=False)


def test_settings_use_every_variable_the_job_sets(monkeypatch: pytest.MonkeyPatch) -> None:
    """Use the host, port, database, user, and password from the Job environment."""

    monkeypatch.setenv("POSTGRES_HOST", "writer.example.internal")
    monkeypatch.setenv("POSTGRES_PORT", "6543")
    monkeypatch.setenv("POSTGRES_DB", "sensor-history")
    monkeypatch.setenv("POSTGRES_USER", "sensor-writer")
    monkeypatch.setenv("POSTGRES_PASSWORD", "test-password")

    assert map_postgres_settings() == PostgresSettings(
        host="writer.example.internal",
        port=6543,
        database="sensor-history",
        user="sensor-writer",
        password="test-password",
    )


def test_settings_default_to_the_map_writer_service(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Select the writer Service and database when only the credentials are set."""

    password_file = tmp_path / "password"
    password_file.write_text("mounted-password\n", encoding="utf-8")
    monkeypatch.setenv("POSTGRES_USER", "ihv-cenic")
    monkeypatch.setenv("POSTGRES_PASSWORD_FILE", str(password_file))

    assert map_postgres_settings() == PostgresSettings(
        host="map-postgis.ihv-cenic.svc.cluster.local",
        port=5432,
        database="ihv-cenic",
        user="ihv-cenic",
        password="mounted-password",
    )


@pytest.mark.parametrize(
    ("present", "message"),
    [
        ({"POSTGRES_PASSWORD": "test-password"}, "POSTGRES_USER is required"),
        ({"POSTGRES_USER": "ihv-cenic"}, "POSTGRES_PASSWORD or POSTGRES_PASSWORD_FILE"),
    ],
)
def test_settings_require_a_user_and_a_password(
    monkeypatch: pytest.MonkeyPatch, present: dict[str, str], message: str
) -> None:
    """Refuse to connect with an option default in place of a missing credential."""

    for name, value in present.items():
        monkeypatch.setenv(name, value)

    with pytest.raises(ValueError, match=message):
        map_postgres_settings()
