"""Keep the frontend's connections to the map Services open between proxied requests."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import socket
import threading
from typing import Any

import requests

from tests.support.map_frontend_nginx_support import (
    FRONTEND_NGINX_CONFIG,
    running_frontend_nginx,
)


# Each cluster Service and the public route that the frontend proxies to it.
SERVICES = {
    "map-stac-api:8080": "/stac/",
    "map-titiler:8000": "/titiler/",
    "map-field-capture-api:8080": "/field-capture-api/",
    "map-better-auth:3000": "/api/auth/",
}
# uvicorn serves STAC, TiTiler, and Field Capture, and Node serves Better Auth. Both close an
# idle connection after 5 seconds by default.
SERVICE_IDLE_SECONDS = 5


class _Recorder(BaseHTTPRequestHandler):
    """Answer each request on a connection that stays open, and record how it arrived."""

    protocol_version = "HTTP/1.1"
    timeout = 10

    def do_GET(self) -> None:
        """Record the protocol and the Connection header, then answer 200."""
        server = self.server
        assert isinstance(server, _CountingServer)
        with server.lock:
            server.requests.append((self.request_version, self.headers.get("Connection")))
        body = b"ok"
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args: object) -> None:
        """Keep the synthetic Service quiet."""


class _CountingServer(ThreadingHTTPServer):
    """Count the connections that the proxy opens."""

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), _Recorder)
        self.lock = threading.Lock()
        self.connections = 0
        self.requests: list[tuple[str, str | None]] = []

    def process_request(
        self, request: socket.socket | tuple[bytes, socket.socket], client_address: Any
    ) -> None:
        """Count one accepted connection."""
        with self.lock:
            self.connections += 1
        super().process_request(request, client_address)


def test_frontend_reuses_one_connection_for_each_service(tmp_path: Path) -> None:
    """Two requests on each proxied route must share one connection to its Service."""
    upstream = _CountingServer()
    thread = threading.Thread(target=upstream.serve_forever, daemon=True)
    thread.start()
    statuses = []
    try:
        services = dict.fromkeys(SERVICES, upstream.server_port)
        with running_frontend_nginx(tmp_path, services=services) as url:
            with requests.Session() as session:
                session.trust_env = False
                for route in SERVICES.values():
                    for _ in range(2):
                        response = session.get(f"{url}{route}probe", timeout=5)
                        statuses.append(response.status_code)
    finally:
        upstream.shutdown()
        upstream.server_close()
        thread.join(timeout=5)

    assert statuses == [200] * 2 * len(SERVICES)
    assert upstream.requests == [("HTTP/1.1", None)] * 2 * len(SERVICES)
    assert upstream.connections == len(SERVICES)


def test_frontend_closes_an_idle_service_connection_first() -> None:
    """Nginx does not resend a POST, so it must not reuse a connection the Service closed."""
    upstreams = re.findall(r"upstream\s+\S+\s*\{([^}]*)\}", FRONTEND_NGINX_CONFIG.read_text())
    servers = {}
    for body in upstreams:
        address = re.search(r"^\s*server\s+(\S+);", body, re.M)
        assert address is not None, body
        servers[address[1]] = body
    assert set(servers) == set(SERVICES)
    for body in servers.values():
        assert re.search(r"^\s*keepalive\s+[1-9][0-9]*;", body, re.M), body
        timeout = re.search(r"^\s*keepalive_timeout\s+([0-9]+)s;", body, re.M)
        assert timeout is not None, body
        assert int(timeout[1]) < SERVICE_IDLE_SECONDS


def test_frontend_proxies_each_cluster_service_through_an_upstream() -> None:
    """A direct ``proxy_pass`` to a Service opens a new connection for each request."""
    text = FRONTEND_NGINX_CONFIG.read_text()
    upstreams = set(re.findall(r"^\s*upstream\s+(\S+)\s*\{", text, re.M))
    targets = re.findall(r"^\s*proxy_pass\s+http://([^/;]+)", text, re.M)
    assert len(targets) == len(SERVICES)
    assert set(targets) <= upstreams
