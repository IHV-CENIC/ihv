"""Run certificate reload checks and expose their freshness without gating database writes."""

import argparse
from contextlib import closing
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import signal
import threading
import time
from typing import Any

import psycopg2

from map.postgres.postgres_source_metrics import SourceMetrics
from map.postgres.postgres_tls_probe import CertificateStatus
from map.postgres.postgres_tls_reload import CertificateFiles, CertificateReloader


class ReloadHealth:
    """Share the latest reload result and detect stalled checks with a monotonic clock."""

    def __init__(self) -> None:
        """Start unhealthy until the first certificate check succeeds."""
        self._lock = threading.Lock()
        self._checked_at: float | None = None
        self._status: CertificateStatus | None = None
        self._error: str | None = "No certificate check has completed."

    def record(self, status: CertificateStatus | None, error: str | None) -> None:
        """Publish one completed check without including private certificate data."""
        with self._lock:
            self._checked_at = time.monotonic()
            self._status = status
            self._error = error

    def response(self, *, maximum_age: float = 90) -> tuple[int, dict[str, Any]]:
        """Return HTTP status and public details, failing when the last result is stale."""
        with self._lock:
            age = time.monotonic() - self._checked_at if self._checked_at is not None else None
            healthy = (
                self._status is not None
                and self._error is None
                and age is not None
                and age <= maximum_age
            )
            return 200 if healthy else 503, {
                "healthy": healthy,
                "age_seconds": age,
                "error": self._error,
                "certificate": asdict(self._status) if self._status else None,
            }


def reload_database() -> bool:
    """Request a local reload using peer authentication and bounded connection/SQL waits."""
    with closing(
        psycopg2.connect(
            host="/var/run/postgresql",
            user="postgres",
            dbname="postgres",
            connect_timeout=5,
            options="-c statement_timeout=5000",
        )
    ) as connection:
        connection.autocommit = True
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_reload_conf()")
            row = cursor.fetchone()
            return row is not None and row[0] is True


def check_once(reloader: CertificateReloader, health: ReloadHealth) -> None:
    """Record one check, retaining failures as health state for a later retry."""
    try:
        status = reloader.check()
    except Exception as error:  # noqa: BLE001 - service boundary reports and retries failures.
        # Database error text can contain connection details. Report only its class.
        health.record(None, f"Certificate reload check failed: {type(error).__name__}.")
    else:
        health.record(status, None)


def health_server(
    health: ReloadHealth, address: tuple[str, int], metrics: SourceMetrics | None = None
) -> ThreadingHTTPServer:
    """Create a public-certificate health endpoint with bounded request reads."""

    class Handler(BaseHTTPRequestHandler):
        """Serve only the reload health route and suppress request logging."""

        def setup(self) -> None:
            """Limit client reads before setting up buffered request streams."""
            self.request.settimeout(2)
            super().setup()

        def do_GET(self) -> None:  # noqa: N802 - stdlib HTTP handler contract.
            """Return current health or reject an unknown route."""
            if self.path == "/metrics" and metrics is not None:
                status, body = metrics.response()
                content_type = "text/plain; version=0.0.4; charset=utf-8"
            elif self.path == "/healthz":
                status, payload = health.response()
                body = json.dumps(payload, sort_keys=True).encode()
                content_type = "application/json"
            else:
                self.send_error(404)
                return
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: Any) -> None:
            """Suppress routine HTTP request logging."""

    return ThreadingHTTPServer(address, Handler)


def main() -> int:
    """Run checks every thirty seconds until the container receives a stop signal."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hostname", required=True)
    parser.add_argument("--certificate", type=Path, required=True)
    parser.add_argument("--private-key", type=Path, required=True)
    parser.add_argument("--authority", type=Path, required=True)
    parser.add_argument("--health-port", type=int, default=8081)
    parser.add_argument("--tls-only", action="store_true", help="Disable Map source metrics")
    args = parser.parse_args()
    reloader = CertificateReloader(
        CertificateFiles(args.certificate, args.private_key, args.authority),
        args.hostname,
        reload_database,
    )
    health = ReloadHealth()
    metrics = None if args.tls_only else SourceMetrics()
    stopped = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stopped.set())
    signal.signal(signal.SIGINT, lambda *_: stopped.set())

    def run_checks() -> None:
        """Keep retrying failures while allowing prompt normal shutdown."""
        while not stopped.is_set():
            check_once(reloader, health)
            stopped.wait(30)

    def collect_metrics() -> None:
        """Collect independently so database delays cannot stall certificate checks."""
        if metrics is None:
            return
        while not stopped.is_set():
            metrics.collect()
            stopped.wait(30)

    metrics_worker = threading.Thread(target=collect_metrics, daemon=True)
    worker = threading.Thread(target=run_checks, daemon=True)
    with health_server(health, ("0.0.0.0", args.health_port), metrics) as server:
        server.timeout = 1
        worker.start()
        if metrics is not None:
            metrics_worker.start()
        while not stopped.is_set():
            server.handle_request()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
