"""Verify the shared local test-server lifecycle."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import urlopen

import pytest

from tests.support.http_server_support import serving


class _Ok(BaseHTTPRequestHandler):
    """Answer every GET with a short body."""

    def do_GET(self) -> None:
        """Send ``ok`` with an exact length."""
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, format: str, *args: object) -> None:
        """Keep test output quiet."""


def test_serving_answers_inside_the_block_and_closes_after_it() -> None:
    """Serve requests during the block, then release the socket."""

    with serving(ThreadingHTTPServer(("127.0.0.1", 0), _Ok)) as server:
        with urlopen(f"http://127.0.0.1:{server.server_port}/", timeout=2) as response:
            assert response.read() == b"ok"

    assert server.socket.fileno() == -1


def test_serving_stops_the_server_when_the_block_raises() -> None:
    """Close the server even when the test body fails."""

    with pytest.raises(RuntimeError, match="body failed"):
        with serving(ThreadingHTTPServer(("127.0.0.1", 0), _Ok)) as server:
            raise RuntimeError("body failed")

    assert server.socket.fileno() == -1
