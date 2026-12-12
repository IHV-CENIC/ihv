"""Verify native source telemetry against PostgreSQL and through the cached HTTP route."""

from http.client import HTTPConnection
from unittest.mock import MagicMock, Mock

import psycopg2
import pytest

from map.postgres.postgres_source_metrics import SourceMetrics
from map.postgres.postgres_tls_service import ReloadHealth, health_server
from tests.support.http_server_support import serving
from tests.support.postgres_runtime_test_support import postgres_socket  # noqa: F401


def test_real_source_without_senders_reports_both_missing(monkeypatch, postgres_socket):  # noqa: F811
    """Exercise actual WAL SQL and report absent senders without inventing lag values."""
    original = psycopg2.connect

    def connect(**kwargs):
        kwargs.update(host=postgres_socket, user="testuser")
        return original(**kwargs)

    monkeypatch.setattr("map.postgres.postgres_source_metrics.psycopg2.connect", connect)
    metrics = SourceMetrics()
    metrics.collect()
    code, body = metrics.response()
    assert code == 200
    assert b"ihv_map_source_in_recovery 0\n" in body
    assert b'ihv_map_source_sender_connected{replica="map-postgis-east"} 0' in body
    assert b'ihv_map_source_sender_connected{replica="map-postgis-pacific"} 0' in body
    wal_line = next(
        line for line in body.splitlines() if line.startswith(b"ihv_map_source_wal_bytes ")
    )
    assert int(wal_line.split()[1]) > 0
    assert b"ihv_map_source_sender_replay_lag_bytes{" not in body


@pytest.mark.parametrize(
    "rows,connected,lag",
    [
        ([("map-postgis-east", "streaming", 123)], 1, 123),
        ([("map-postgis-east", "catchup", 123)], 0, None),
        ([("map-postgis-east", "streaming", None)], 1, None),
        ([("map-postgis-east", "streaming", 0)] * 2, 0, None),
    ],
)
def test_sender_values_and_closed_readonly_connection(monkeypatch, rows, connected, lag):
    """Report a lone streaming sender and its known lag, and close the read-only connection."""
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = (False, 4096)
    cursor.fetchall.return_value = rows
    connect = Mock(return_value=connection)
    monkeypatch.setattr("map.postgres.postgres_source_metrics.psycopg2.connect", connect)
    metrics = SourceMetrics()
    metrics.collect()
    code, body = metrics.response()
    assert code == 200
    assert (
        f'ihv_map_source_sender_connected{{replica="map-postgis-east"}} {connected}'.encode()
        in body
    )
    value = b'ihv_map_source_sender_replay_lag_bytes{replica="map-postgis-east"}'
    if lag is None:
        assert value not in body
    else:
        assert value + f" {lag}\n".encode() in body
    assert "default_transaction_read_only=on" in connect.call_args.kwargs["options"]
    connection.close.assert_called_once_with()


def test_http_stale_failure_recovery_does_not_change_certificate_health(monkeypatch):
    """Serve metrics only while fresh, hide errors, and leave certificate health unchanged."""
    clock = [100.0]
    monkeypatch.setattr(
        "map.postgres.postgres_source_metrics.time.monotonic", lambda: clock[0]
    )
    metrics = SourceMetrics()
    read = Mock(side_effect=[b"metric 1\n", RuntimeError("private detail"), b"metric 2\n"])
    monkeypatch.setattr(metrics, "_read_database", read)
    health = ReloadHealth()
    with serving(health_server(health, ("127.0.0.1", 0), metrics)) as server:
        connection = HTTPConnection("127.0.0.1", server.server_port, timeout=2)
        try:
            for collect, advance, expected in [
                (False, 0, 503),
                (True, 0, 200),
                (False, 91, 503),
                (True, 0, 503),
                (True, 0, 200),
            ]:
                clock[0] += advance
                if collect:
                    metrics.collect()
                connection.request("GET", "/metrics")
                response = connection.getresponse()
                assert response.status == expected
                assert b"private detail" not in response.read()
                assert health.response()[0] == 503
        finally:
            connection.close()


def test_missing_wal_row_returns_unavailable(monkeypatch):
    """Reject an absent WAL row and close the failed collection connection."""
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = None
    monkeypatch.setattr(
        "map.postgres.postgres_source_metrics.psycopg2.connect", lambda **_: connection
    )
    metrics = SourceMetrics()
    metrics.collect()
    assert metrics.response() == (503, b"# Native source metrics are unavailable.\n")
    connection.close.assert_called_once_with()
    cursor.fetchall.assert_not_called()
