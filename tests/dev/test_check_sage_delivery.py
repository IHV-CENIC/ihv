"""Verify Sage delivery through bounded HTTP readback without retaining sensor values."""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import subprocess
import sys
import threading

import pytest


PLUGIN = "registry.sagecontinuum.org/ordingj/ihv-cenic-chirpstack-devices:0.2.5"


def _row(**changes):
    """Build a synthetic measurement with the published source-identity contract."""
    row = {
        "timestamp": (datetime.now(timezone.utc) - timedelta(seconds=20)).isoformat(),
        "name": "temperature",
        "value": "PRIVATE_SENSOR_VALUE",
        "meta": {
            "vsn": "H02A",
            "task": "ihv-cenic-chirpstack-devices",
            "plugin": PLUGIN,
            "devEui": "PRIVATE_DEVICE_ID",
            "deviceName": "PRIVATE_DEVICE_NAME",
            "deduplicationId": "PRIVATE_EVENT_ID",
            "fCnt": "0",
            "units": "degC",
        },
    }
    row.update(changes)
    return row


@contextmanager
def _server(body, status=200, content_length=None, slow=False):
    """Serve one bounded API response and retain only the diagnostic's request."""
    requests = []

    class Handler(BaseHTTPRequestHandler):
        """Provide a real HTTP seam for the readback command."""

        def log_message(self, *args):
            """Keep synthetic payloads out of HTTP test logs."""

        def do_POST(self):
            """Record the query and return the selected response bytes."""
            requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(status)
            if content_length is not None:
                self.send_header("Content-Length", str(content_length))
            self.end_headers()
            try:
                if slow:
                    for byte in body:
                        self.wfile.write(bytes([byte]))
                        self.wfile.flush()
                        if stopped.wait(0.02):
                            break
                else:
                    self.wfile.write(body)
            except OSError:
                pass

    stopped = threading.Event()
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=lambda: server.serve_forever(poll_interval=0.01))
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/query", requests
    finally:
        stopped.set()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def _run(body, status=200, content_length=None, slow=False, timeout_seconds=20):
    """Run the public CLI against an actual local HTTP server."""
    with _server(body, status, content_length, slow) as (url, requests):
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "dev.checks.check_sage_delivery",
                "--api-url",
                url,
                "--plugin",
                PLUGIN,
                "--timeout-seconds",
                str(timeout_seconds),
            ],
            capture_output=True,
            text=True,
            timeout=5,
        )
    return result, json.loads(result.stdout), requests


def test_delivery_reports_only_safe_summary():
    """A fresh matching app record proves delivery without exposing source values."""
    result, report, requests = _run(json.dumps(_row()).encode() + b"\n")
    assert result.returncode == 0, result.stderr
    assert report["status"] == "pass"
    assert report["records"] == 1
    assert report["records_with_units"] == 1
    assert report["latest_timestamp"]
    assert len(requests) == 1
    assert requests[0]["filter"] == {"vsn": "H02A", "task": "ihv-cenic-chirpstack-devices"}
    assert (
        datetime.fromisoformat(requests[0]["end"])
        - datetime.fromisoformat(requests[0]["start"])
    ).total_seconds() == 120
    assert "PRIVATE_" not in result.stdout + result.stderr


@pytest.mark.parametrize(
    "body,reason",
    [
        (b"", "no_application_records"),
        (b"not JSON\n", "invalid_response"),
        (b"[]\n", "invalid_response"),
        (b"x" * (4 * 1024 * 1024 + 1), "response_too_large"),
    ],
    ids=["empty", "invalid-json", "invalid-envelope", "oversized"],
)
def test_empty_or_invalid_success_response_fails(body, reason):
    """HTTP success alone cannot qualify delivery."""
    result, report, _ = _run(body)
    assert result.returncode == 1
    assert report["status"] == "fail"
    assert reason in report["failures"]


@pytest.mark.parametrize(
    "problem,reason",
    [
        ("identity", "missing_source_identity"),
        ("system_only", "unexpected_target"),
        ("version", "unexpected_plugin"),
        ("stale", "invalid_timestamp"),
        ("future", "invalid_timestamp"),
    ],
)
def test_wrong_or_unqualified_records_fail(problem, reason):
    """Other targets, old records and incomplete metadata cannot replace app proof."""
    row = _row()
    if problem == "identity":
        row["meta"].pop("deduplicationId")
    elif problem == "system_only":
        row["meta"]["task"] = "system-metrics"
    elif problem == "version":
        row["meta"]["plugin"] = PLUGIN.replace("0.2.5", "0.2.4")
    else:
        delta = -600 if problem == "stale" else 600
        row["timestamp"] = (datetime.now(timezone.utc) + timedelta(seconds=delta)).isoformat()
    result, report, _ = _run(json.dumps(row).encode())
    assert result.returncode == 1
    assert reason in report["failures"]
    assert "PRIVATE_" not in result.stdout + result.stderr


def test_http_error_does_not_retain_response_body():
    """An HTTP failure retains its status while discarding the server body."""
    result, report, _ = _run(b"PRIVATE_SERVER_ERROR", 401)
    assert result.returncode == 1
    assert report["http_status"] == 401
    assert report["failures"] == ["http_error"]
    assert "PRIVATE_" not in result.stdout + result.stderr


def test_truncated_response_cannot_qualify_a_complete_first_record():
    """A partial HTTP response cannot turn one valid row into delivery proof."""
    body = json.dumps(_row()).encode()
    result, report, _ = _run(body, content_length=len(body) + 100)
    assert result.returncode == 1
    assert report["failures"] == ["transport_error"]
    assert "PRIVATE_" not in result.stdout + result.stderr


def test_missing_measurement_cannot_qualify_metadata_only():
    """Metadata and a timestamp need an actual measurement to prove delivery."""
    row = _row()
    row.pop("value")
    result, report, _ = _run(json.dumps(row).encode())
    assert result.returncode == 1
    assert report["failures"] == ["invalid_response"]


@pytest.mark.parametrize(
    "value",
    [None, [], {}, float("nan"), float("inf")],
    ids=["null", "list", "object", "nan", "infinite"],
)
def test_invalid_measurement_values_fail(value):
    """Only finite scalar measurements can prove delivery."""
    result, report, _ = _run(json.dumps(_row(value=value)).encode())
    assert result.returncode == 1
    assert "invalid_response" in report["failures"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("devEui", []),
        ("deviceName", {}),
        ("deduplicationId", 4),
        ("fCnt", {}),
        ("fCnt", True),
        ("fCnt", "-1"),
    ],
)
def test_malformed_source_identity_fails(field, value):
    """Containers, booleans and invalid frame counters cannot supply source identity."""
    row = _row()
    row["meta"][field] = value
    result, report, _ = _run(json.dumps(row).encode())
    assert result.returncode == 1
    assert "missing_source_identity" in report["failures"]


def test_continuous_slow_response_hits_whole_request_deadline():
    """Progress on the socket must not defeat the complete-request deadline."""
    result, report, requests = _run(b" " * 2048, slow=True, timeout_seconds=2)
    assert len(requests) == 1
    assert result.returncode == 1
    assert report["failures"] == ["request_deadline"]
