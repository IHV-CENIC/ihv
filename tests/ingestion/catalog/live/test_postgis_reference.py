"""Exercise transient boundary reads at the live catalog connection seam."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import psycopg2
import pytest

from ingestion.catalog.live import postgis_reference


@pytest.mark.parametrize(
    "failure",
    [
        "FATAL: the database system is shutting down",
        "connection to server at map-postgis failed: Connection timed out",
    ],
)
def test_boundary_read_recovers_after_transient_postgis_connect_failure(
    monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    """The two observed outage signatures must not fail a read-only report step."""

    store = MagicMock()
    store.schema = "gis"
    store.connection.cursor.return_value.__enter__.return_value.fetchall.return_value = [
        (
            "boundary-1",
            "A",
            "vineyard_block",
            "s3://source",
            None,
            '{"type":"Polygon","coordinates":[]}',
        )
    ]
    attempts = 0

    def connect() -> MagicMock:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise psycopg2.OperationalError(failure)
        return store

    monkeypatch.setattr(postgis_reference.LiveCatalogStore, "from_env", connect)
    with patch("time.sleep"):
        records = postgis_reference.load_postgis_boundary_records()

    assert attempts == 2
    assert records[0]["boundary_id"] == "boundary-1"
    store.close.assert_called_once()


def test_boundary_read_does_not_retry_bad_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An operator error must remain visible after its first attempt."""

    attempts = 0

    def connect() -> MagicMock:
        nonlocal attempts
        attempts += 1
        raise psycopg2.OperationalError("FATAL: password authentication failed")

    monkeypatch.setattr(postgis_reference.LiveCatalogStore, "from_env", connect)
    with pytest.raises(psycopg2.OperationalError, match="password authentication failed"):
        postgis_reference.load_postgis_boundary_records()
    assert attempts == 1


def test_boundary_read_stops_after_bounded_transient_attempts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A prolonged outage must fail after a finite number of connection attempts."""

    attempts = 0

    def connect() -> MagicMock:
        nonlocal attempts
        attempts += 1
        raise psycopg2.OperationalError("Connection timed out")

    monkeypatch.setattr(postgis_reference.LiveCatalogStore, "from_env", connect)
    with (
        patch("time.sleep") as sleep,
        pytest.raises(psycopg2.OperationalError, match="Connection timed out"),
    ):
        postgis_reference.load_postgis_boundary_records()

    assert attempts == 6
    assert sleep.call_count == 5
