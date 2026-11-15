"""Exercise quality-aware exports through real anonymous and standby HTTP hops."""

from contextlib import contextmanager
import csv
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import re
from threading import Thread
from urllib.parse import parse_qs, urlsplit

import pytest

from sensors.influxdb.public_api.server import PublicAPI, handler_for
from sensors.influxdb.public_client import load_public_readings
from sensors.influxdb.public_readings import COLUMNS, METADATA_COLUMNS

QUALITY = ("response_format", "checksum_status", "potential_quality", "temperature_quality")


@contextmanager
def api_pair(*, gap=False, corrupt=False):
    """Serve actual API decoding against a local standby with no real credentials."""
    upstream_requests = []
    public_requests = []

    class Standby(BaseHTTPRequestHandler):
        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            offset = int(re.search(r"offset: (\d+)", payload["query"])[1])
            upstream_requests.append((offset, self.headers.get("Authorization")))
            out = io.StringIO()
            writer = csv.writer(out)
            writer.writerow(["_time", "_value", "dev_eui", "private_extra"])
            if gap and offset == 0:
                for _ in range(10000):
                    writer.writerow(
                        ["2026-07-20T01:00:00Z", "-9999 20", "private-eui", "private-tag"]
                    )
            writer.writerow(
                [
                    "2026-07-20T01:00:00.123456789Z",
                    "-536.5 26.0v",
                    "private-eui",
                    "private-tag",
                ]
            )
            body = out.getvalue().encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/csv")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    class API(PublicAPI):
        def get(self, path):
            status, body = super().get(path)
            if corrupt and status == 200 and body.get("readings"):
                body["readings"][0]["checksum_status"] = "private-payload-is-not-a-status"
            return status, body

    standby = ThreadingHTTPServer(("127.0.0.1", 0), Standby)
    api = API("fake-upstream-only", b"a" * 32, host=f"http://127.0.0.1:{standby.server_port}")
    original = handler_for(api)

    class Handler(original):
        def do_GET(self):
            public_requests.append((self.path, dict(self.headers)))
            super().do_GET()

    public = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threads = [
        Thread(target=server.serve_forever, daemon=True) for server in (standby, public)
    ]
    for thread in threads:
        thread.start()
    try:
        yield (
            f"http://127.0.0.1:{public.server_port}/anonymous/v1",
            upstream_requests,
            public_requests,
        )
    finally:
        for server in (public, standby):
            server.shutdown()
            server.server_close()
        for thread in threads:
            thread.join(timeout=5)
            assert not thread.is_alive()


@pytest.mark.parametrize("metadata", [False, True])
def test_quality_export_preserves_flags_metadata_and_empty_page_progress(metadata):
    """An empty decoder page advances and both HTTP hops retain the public credential split."""
    with api_pair(gap=True) as (url, upstream, requests):
        frame = load_public_readings(
            ("matric_potential_kpa",),
            start="2026-07-20T00:00:00Z",
            stop="2026-07-21T00:00:00Z",
            include_metadata=metadata,
            include_quality=True,
            base_url=url,
        )
    assert list(frame.columns) == list(
        COLUMNS + (METADATA_COLUMNS if metadata else ()) + QUALITY
    )
    assert frame["value"].tolist() == [-536.5]
    assert frame["checksum_status"].tolist() == ["unavailable"]
    assert frame["response_format"].tolist() == ["historical_v_terminated_pair"]
    assert frame.iloc[0]["time"].isoformat() == "2026-07-20T01:00:00.123456789+00:00"
    assert [offset for offset, _ in upstream] == [0, 10000]
    assert all(token == "Token fake-upstream-only" for _, token in upstream)
    for path, headers in requests:
        assert parse_qs(urlsplit(path).query)["include_quality"] == ["true"]
        assert not any(name.lower() == "authorization" for name in headers)
    assert "private-tag" not in frame.to_csv(index=False)
    assert "private-eui" not in frame.to_csv(index=False)


def test_quality_client_rejects_unapproved_provenance_values():
    """A backend regression cannot turn an approved flag into a raw-payload channel."""
    with api_pair(corrupt=True) as (url, _, _):
        with pytest.raises(ValueError, match="quality"):
            load_public_readings(
                ("matric_potential_kpa",),
                start="2026-07-20T00:00:00Z",
                stop="2026-07-21T00:00:00Z",
                include_quality=True,
                base_url=url,
            )
