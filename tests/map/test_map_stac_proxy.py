"""Check the public STAC proxy's forwarding contract through a real Nginx worker."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import socket
import subprocess
import threading
import time

import pytest
import requests

from dev.checks.check_nginx_config import testable_nginx_config as nginx_config


ROOT = Path(__file__).resolve().parents[2]


class EchoHeaders(BaseHTTPRequestHandler):
    """Return only the synthetic request received from the local proxy."""

    def do_GET(self):
        """Return the proxy's upstream path and headers for contract assertions."""
        body = json.dumps(
            {
                "path": self.path,
                "headers": {name.lower(): value for name, value in self.headers.items()},
            }
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        """Keep the synthetic server quiet during the contract checks."""
        pass


@pytest.fixture(scope="module")
def stac_proxy(tmp_path_factory):
    """Run the authored proxy fragment against one local header echo server."""
    binary = shutil.which("nginx")
    assert binary is not None, "Nginx is required by the repository validation tools"
    temporary = tmp_path_factory.mktemp("stac-proxy")
    server = ThreadingHTTPServer(("127.0.0.1", 0), EchoHeaders)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    fragment = (ROOT / "map/frontend/nginx.conf").read_text()
    fragment = fragment.replace("listen 8080;", f"listen {port};")
    fragment = fragment.replace(
        "http://map-stac-api:8080/", f"http://127.0.0.1:{server.server_port}/"
    )
    config = temporary / "nginx.conf"
    config.write_text(nginx_config(fragment, pid_path=temporary / "nginx.pid"))
    session = requests.Session()
    session.trust_env = False
    url = f"http://127.0.0.1:{port}"
    with (temporary / "nginx.log").open("wb") as log:
        process = subprocess.Popen(
            [binary, "-c", str(config), "-p", f"{temporary}/", "-g", "daemon off;"],
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 10
            while True:
                assert process.poll() is None, (temporary / "nginx.log").read_text()
                try:
                    response = session.get(url + "/healthz", timeout=1)
                    response.raise_for_status()
                    break
                except requests.RequestException:
                    assert time.monotonic() < deadline, (
                        "Local Nginx startup exceeded ten seconds"
                    )
                    time.sleep(0.05)
            yield session, url
        finally:
            session.close()
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


@pytest.mark.parametrize(
    ("extra", "expected_scheme"),
    [
        ({"X-Forwarded-Proto": "https"}, "https"),
        ({}, "http"),
        ({"X-Forwarded-Proto": "unsupported"}, "http"),
        (
            {"X-Forwarded-Proto": "https", "Forwarded": "proto=http;host=spoof.invalid:1234"},
            "https",
        ),
        (
            {
                "X-Forwarded-Proto": "https",
                "X-Forwarded-Host": "spoof.invalid",
                "X-Forwarded-Port": "1234",
            },
            "https",
        ),
    ],
)
def test_stac_proxy_preserves_public_mount_and_forwarding(stac_proxy, extra, expected_scheme):
    """Keep the mount, trusted scheme and host while withholding private cookies."""
    session, url = stac_proxy
    response = session.get(
        url + "/stac/collections?limit=1",
        headers={
            "Host": "catalog.example.test",
            "Cookie": "synthetic-private-cookie",
            **extra,
        },
        timeout=5,
    )
    response.raise_for_status()
    data = response.json()
    assert data["path"] == "/collections?limit=1"
    assert data["headers"]["host"] == "catalog.example.test"
    assert data["headers"]["x-forwarded-host"] == "catalog.example.test"
    assert data["headers"]["x-forwarded-proto"] == expected_scheme
    assert not {"forwarded", "x-forwarded-port", "cookie"} & data["headers"].keys()
