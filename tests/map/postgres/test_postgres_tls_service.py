"""Verify reload failures and stale results remain visible through the HTTP endpoint."""

from http.client import HTTPConnection
import json
from unittest.mock import MagicMock, Mock

import pytest

from map.postgres.postgres_tls_probe import CertificateStatus, check_reload_health
from map.postgres.postgres_tls_service import (
    ReloadHealth,
    check_once,
    health_server,
    reload_database,
)
from tests.support.http_server_support import serving


@pytest.mark.parametrize("fails", [False, True])
def test_database_connection_closes_after_reload(monkeypatch, fails):
    """Close the local reload connection once, whether the reload query succeeds or fails."""
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = (True,)
    if fails:
        cursor.execute.side_effect = RuntimeError("query failed")
    connect = Mock(return_value=connection)
    monkeypatch.setattr("map.postgres.postgres_tls_service.psycopg2.connect", connect)
    if fails:
        with pytest.raises(RuntimeError, match="query failed"):
            reload_database()
    else:
        assert reload_database() is True
    connection.close.assert_called_once_with()
    assert connection.autocommit is True
    assert connect.call_args.kwargs["host"] == "/var/run/postgresql"


def test_health_fails_until_verified_and_after_stall(monkeypatch):
    """Report unhealthy before the first verified check and after results go stale."""
    clock = [100.0]
    monkeypatch.setattr("map.postgres.postgres_tls_service.time.monotonic", lambda: clock[0])
    health = ReloadHealth()
    assert health.response()[0] == 503
    health.record(CertificateStatus("2026-12-01", 1000, "public-fingerprint"), None)
    assert health.response()[0] == 200
    clock[0] += 91
    code, payload = health.response()
    assert code == 503
    assert payload["age_seconds"] == 91
    assert payload["healthy"] is False


def test_failed_check_removes_success_and_next_check_recovers():
    """Fail health on a failed check, hide its message, and recover on the next success."""
    health = ReloadHealth()
    status = CertificateStatus("2026-12-01", 1000, "public-fingerprint")
    reloader = Mock()
    reloader.check.side_effect = [status, RuntimeError("private connection details"), status]
    check_once(reloader, health)
    assert health.response()[0] == 200
    check_once(reloader, health)
    code, payload = health.response()
    assert code == 503
    assert "RuntimeError" in payload["error"]
    assert "private connection details" not in json.dumps(payload)
    check_once(reloader, health)
    assert health.response()[0] == 200


def test_http_endpoint_reports_reload_state_without_database_access():
    """Answer health and unknown routes from reload state alone."""
    health = ReloadHealth()
    with serving(health_server(health, ("127.0.0.1", 0))) as server:
        connection = HTTPConnection("127.0.0.1", server.server_port, timeout=2)
        try:
            connection.request("GET", "/healthz")
            response = connection.getresponse()
            assert response.status == 503
            assert json.loads(response.read())["healthy"] is False
            with pytest.raises(RuntimeError, match="endpoint failed"):
                check_reload_health("127.0.0.1", server.server_port)
            health.record(CertificateStatus("2026-12-01", 1000, "public-fingerprint"), None)
            connection.request("GET", "/healthz")
            response = connection.getresponse()
            assert response.status == 200
            assert json.loads(response.read())["healthy"] is True
            check_reload_health("127.0.0.1", server.server_port)
            connection.request("GET", "/unknown")
            response = connection.getresponse()
            assert response.status == 404
            response.read()
        finally:
            connection.close()


@pytest.mark.parametrize("tls_only", [False, True])
def test_cli_serves_health_and_no_metrics_with_or_without_tls_only(tmp_path, tls_only):
    """Run the real daemon CLI, which serves health and no metrics, and still accepts the
    `--tls-only` flag that the pinned CVAT source values pass."""
    import socket
    import subprocess
    import sys
    import time

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    args = [
        sys.executable,
        "-m",
        "map.postgres.postgres_tls_service",
        "--hostname",
        "localhost",
        "--certificate",
        str(tmp_path / "missing.crt"),
        "--private-key",
        str(tmp_path / "missing.key"),
        "--authority",
        str(tmp_path / "missing-ca.crt"),
        "--health-port",
        str(port),
    ]
    if tls_only:
        args.append("--tls-only")
    process = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        deadline = time.monotonic() + 10
        while True:
            connection = HTTPConnection("127.0.0.1", port, timeout=1)
            try:
                connection.request("GET", "/healthz")
                response = connection.getresponse()
                assert response.status == 503
                assert json.loads(response.read())["healthy"] is False
                break
            except OSError:
                assert process.poll() is None, "TLS daemon exited before serving health"
                if time.monotonic() >= deadline:
                    raise TimeoutError("TLS daemon did not serve health") from None
                time.sleep(0.05)
            finally:
                connection.close()
        connection = HTTPConnection("127.0.0.1", port, timeout=1)
        try:
            connection.request("GET", "/metrics")
            response = connection.getresponse()
            assert response.status == 404
            response.read()
        finally:
            connection.close()
    finally:
        process.terminate()
        try:
            stdout, stderr = process.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate(timeout=5)
            raise
    assert process.returncode == 0, stdout.decode() + stderr.decode()
