"""Run the map frontend's Nginx configuration as a real local process for proxy tests."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
import http.client
from pathlib import Path
import re
import shutil
import socket
import subprocess
import time

from dev.checks import check_nginx_config


FRONTEND_NGINX_CONFIG = Path(__file__).parents[2] / "map/frontend/nginx.conf"


def _free_port() -> int:
    """Return a local TCP port that was free when this function bound it."""

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _healthy(port: int) -> bool:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        connection.request("GET", "/healthz")
        response = connection.getresponse()
        response.read()
        return response.status == 200
    except (OSError, http.client.HTTPException):
        return False
    finally:
        connection.close()


@contextmanager
def running_frontend_nginx(
    directory: Path,
    *,
    services: Mapping[str, int] | None = None,
    root: Path | None = None,
) -> Iterator[str]:
    """Run the frontend configuration on a free local port and yield its base URL.

    Args:
        directory: Writable folder for the configuration, the process ID, and the log.
        services: Local port for each cluster Service address in an upstream ``server``
            line, such as ``map-stac-api:8080``. Each other Service points at
            ``127.0.0.1`` on its cluster port.
        root: Static file folder in place of ``/usr/share/nginx/html``.

    Yields:
        The ``http://127.0.0.1:<port>`` base URL after ``/healthz`` returns 200.
    """

    binary = shutil.which("nginx")
    assert binary is not None, "Nginx is required by the repository validation tools"
    port = _free_port()
    fragment = FRONTEND_NGINX_CONFIG.read_text()
    fragment = fragment.replace("listen 8080;", f"listen 127.0.0.1:{port};")
    for service, local_port in (services or {}).items():
        fragment, count = re.subn(
            rf"^(\s*server\s+){re.escape(service)};",
            rf"\g<1>127.0.0.1:{local_port};",
            fragment,
            flags=re.M,
        )
        assert count == 1, f"No single upstream server line names {service}"
    if root is not None:
        fragment = fragment.replace("/usr/share/nginx/html", str(root))
    config = directory / "nginx.conf"
    config.write_text(
        check_nginx_config.testable_nginx_config(fragment, pid_path=directory / "nginx.pid")
    )
    log_path = directory / "nginx.log"
    with log_path.open("wb") as log:
        process = subprocess.Popen(
            [binary, *check_nginx_config.testable_nginx_options(config), "-g", "daemon off;"],
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 10
            while not _healthy(port):
                assert process.poll() is None, log_path.read_text()
                assert time.monotonic() < deadline, "Nginx did not start in 10 seconds"
                time.sleep(0.05)
            yield f"http://127.0.0.1:{port}"
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


__all__ = ["FRONTEND_NGINX_CONFIG", "running_frontend_nginx"]
