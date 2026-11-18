"""Check bounded capture-gallery delivery evidence without retaining source bodies."""

import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import subprocess
from threading import Thread

import pytest

from map.scripts.check_gallery_delivery import collect, probe


@pytest.mark.parametrize("payload", [b'{"sets":[{},{}]}', b"<html>gateway</html>"])
def test_probe_records_status_and_hash_without_body(payload):
    """Successful transport distinguishes a valid manifest from a gateway HTML response."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        result = probe(f"http://127.0.0.1:{server.server_port}/", manifest=True)
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
    assert result["status"] == 200
    assert result["sha256"] == hashlib.sha256(payload).hexdigest()
    assert result["bytes"] == len(payload)
    assert result["valid_manifest"] is payload.startswith(b"{")
    assert result.get("set_count") == (2 if payload.startswith(b"{") else None)
    assert payload.decode() not in json.dumps(result)


def test_collector_deadlines_and_worker_failures_retain_all_endpoint_results(monkeypatch):
    """One stalled endpoint cannot suppress the remaining bounded diagnostic probes."""
    calls = []

    def run(command, **kwargs):
        calls.append((command, kwargs))
        if len(calls) == 1:
            raise subprocess.TimeoutExpired(command, kwargs["timeout"])
        if len(calls) == 2:
            return subprocess.CompletedProcess(command, 1, stdout="", stderr="private body")
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=json.dumps(
                {
                    "status": 200,
                    "bytes": 5,
                    "sha256": "abc",
                    "valid_manifest": True,
                    "elapsed_seconds": 0.1,
                }
            ),
        )

    monkeypatch.setattr(subprocess, "run", run)
    result = collect()
    assert len(result["probes"]) == len(calls) == 4
    assert all(kwargs["timeout"] == 6 for _, kwargs in calls)
    assert result["probes"][0]["error"] == "deadline"
    assert result["probes"][1]["error"] == "worker-failure"
    assert "private body" not in json.dumps(result)
    assert result["healthy"] is False
