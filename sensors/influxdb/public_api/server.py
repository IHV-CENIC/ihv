"""Serve a sanitized, anonymous, read-only API using only the InfluxDB standby."""

from __future__ import annotations

from collections import Counter
from collections.abc import Buffer, Callable
from dataclasses import dataclass
from functools import partial
from http.client import HTTPException, HTTPResponse, IncompleteRead
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import csv
import io
import json
import os
import threading
import time
from urllib.error import HTTPError, URLError
from typing import TypeVar
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from sensors.influxdb.public_readings import PublicResponse
from sensors.influxdb.public_api.query import (
    MEASUREMENTS,
    ResponseLimit,
    Selection,
    public_rows,
    sensor_identities,
)
from sensors.influxdb.public_api.summaries import (
    PublicSummaryResponse,
    SummarySelection,
    summarize,
)


class NoRedirect(HTTPRedirectHandler):
    """Prevent forwarding the read credential to a different HTTP endpoint."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        """Fail closed if the standby unexpectedly sends a redirect."""
        fp.close()
        raise ValueError("Unexpected upstream redirect")


MAX_RESPONSE_BYTES = 16 * 1024 * 1024
# A summary streams its standby body and keeps only its buckets in memory.
SUMMARY_MAX_RESPONSE_BYTES = 64 * 1024 * 1024
# The API answers only after a summary ends, and the Ingress waits 70 seconds for an answer.
# A summary stops reading 50 seconds after its request starts, and each read waits at most 15.
SUMMARY_DEADLINE_SECONDS = 50.0
SUMMARY_READ_TIMEOUT_SECONDS = 15.0
T = TypeVar("T")
U = TypeVar("U")


class CappedBody(io.RawIOBase):
    """Stream a response body and fail past a byte limit or an optional total deadline."""

    def __init__(self, source: HTTPResponse, limit: int, deadline: float | None = None):
        self.source, self.limit, self.total, self.deadline = source, limit, 0, deadline

    def readable(self) -> bool:
        """Mark the stream readable for the buffered and text wrappers."""
        return True

    def readinto(self, buffer: Buffer, /) -> int:
        """Count each read and stop the stream at its limit."""
        if self.deadline is not None and time.monotonic() > self.deadline:
            raise TimeoutError("Upstream response exceeded the summary deadline")
        view = memoryview(buffer)
        count = self.source.readinto(view)
        # The standard reader returns 0 at an early end. Fail when a declared length is unmet.
        if not count and len(view) and self.source.length:
            raise IncompleteRead(b"", self.source.length)
        self.total += count
        if self.total > self.limit:
            raise ResponseLimit("Upstream response exceeded the response limit")
        return count


@dataclass(frozen=True)
class StandbyRoute:
    """A route that queries the standby: its parser, its query capacity, and its guidance."""

    # Parse the query into a call that runs the standby query.
    prepare: Callable[[str], Callable[[], object]]
    slots: threading.BoundedSemaphore
    guidance: str


class PublicAPI:
    """Own the read credential, anonymous quota, and low-cardinality metrics."""

    def __init__(
        self,
        token: str,
        alias_key: bytes,
        *,
        host: str = "http://influxdb-standby:80",
        rate: float = 10,
        burst: int = 120,
        concurrency: int = 8,
        summary_concurrency: int = 2,
    ) -> None:
        """Require credentials before serving and bound concurrent upstream queries."""
        if not token or len(alias_key) < 32:
            raise ValueError("A read token and an alias key of at least 32 bytes are required")
        if rate <= 0 or burst < 1 or concurrency < 1 or summary_concurrency < 1:
            raise ValueError("Rate, burst, and concurrency must be positive")
        self.token, self.alias_key, self.host = token, alias_key, host.rstrip("/")
        self.rate, self.burst = rate, burst
        self.tokens, self.updated = float(burst), time.monotonic()
        self.lock = threading.Lock()
        self.slots = threading.BoundedSemaphore(concurrency)
        # Summaries decode a whole window in this process, so fewer run at once.
        self.summary_slots = threading.BoundedSemaphore(summary_concurrency)
        self.routes = {
            "/anonymous/v1/readings": StandbyRoute(
                lambda query: partial(self.query, Selection.parse(query)),
                self.slots,
                "Invalid selection: use measurement, timezone-aware start/stop, limit, "
                "and offset",
            ),
            "/anonymous/v1/summaries": StandbyRoute(
                lambda query: partial(self.summaries, SummarySelection.parse(query)),
                self.summary_slots,
                "Invalid selection: use measurement, timezone-aware start/stop, and "
                "interval_seconds",
            ),
        }
        self.counts: Counter[int] = Counter()
        self.upstream_failures: Counter[tuple[str, str]] = Counter()
        self.upstream_active = 0
        self.upstream_attempts = 0
        self.upstream_seconds = 0.0

    def admit(self) -> bool:
        """Apply a global per-process bucket without trusting forwarded client headers."""
        with self.lock:
            now = time.monotonic()
            self.tokens = min(self.burst, self.tokens + (now - self.updated) * self.rate)
            self.updated = now
            if self.tokens < 1:
                return False
            self.tokens -= 1
            return True

    def record(self, status: int) -> None:
        """Record only status codes, never URLs, identities, or response values."""
        with self.lock:
            self.counts[status] += 1

    def metrics(self) -> bytes:
        """Expose stable zero series so rate calculations include the first rejection."""
        with self.lock:
            lines = ["# TYPE ihv_influx_public_requests_total counter"]
            for status in (200, 400, 404, 405, 429, 502, 503):
                lines.append(
                    f'ihv_influx_public_requests_total{{status="{status}"}} '
                    f"{self.counts[status]}"
                )
            lines.extend(
                [
                    "# TYPE ihv_influx_public_upstream_in_flight gauge",
                    f"ihv_influx_public_upstream_in_flight {self.upstream_active}",
                    "# TYPE ihv_influx_public_upstream_duration_seconds summary",
                    f"ihv_influx_public_upstream_duration_seconds_sum {self.upstream_seconds}",
                    "ihv_influx_public_upstream_duration_seconds_count "
                    f"{self.upstream_attempts}",
                    "# TYPE ihv_influx_public_upstream_failures_total counter",
                ]
            )
            for stage in ("headers", "body", "decode"):
                for reason in (
                    "http",
                    "timeout",
                    "transport",
                    "response_limit",
                    "invalid_response",
                    "unexpected",
                ):
                    count = self.upstream_failures[stage, reason]
                    lines.append(
                        "ihv_influx_public_upstream_failures_total"
                        f'{{stage="{stage}",reason="{reason}"}} {count}'
                    )
            return ("\n".join(lines) + "\n").encode()

    def query(self, selection: Selection) -> PublicResponse:
        """Read one bounded page of readings."""

        return self._upstream(
            selection.flux(),
            lambda response: CappedBody(response, MAX_RESPONSE_BYTES).readall(),
            lambda raw: public_rows(raw.decode(), selection, self.alias_key),
        )

    def summaries(self, selection: SummarySelection) -> PublicSummaryResponse:
        """Summarize the streamed window. Its decode failures count in the body stage."""

        deadline = time.monotonic() + SUMMARY_DEADLINE_SECONDS

        def read(response: HTTPResponse) -> PublicSummaryResponse:
            body = io.BufferedReader(
                CappedBody(response, SUMMARY_MAX_RESPONSE_BYTES, deadline)
            )
            lines = io.TextIOWrapper(body, encoding="utf-8", newline="")
            return summarize(lines, selection, self.alias_key)

        return self._upstream(
            selection.flux(), read, lambda summary: summary, SUMMARY_READ_TIMEOUT_SECONDS
        )

    def _upstream(
        self,
        flux: str,
        read: Callable[[HTTPResponse], U],
        decode: Callable[[U], T],
        timeout: float = 60,
    ) -> T:
        """Run one standby query with no redirects or primary fallback configured."""
        payload = {
            "query": flux,
            "type": "flux",
            "dialect": {"annotations": [], "header": True},
        }
        request = Request(
            self.host + "/api/v2/query?" + urlencode({"org": "Iron Horse Vineyards"}),
            data=json.dumps(payload).encode(),
            headers={
                "Authorization": f"Token {self.token}",
                "Content-Type": "application/json",
                "Accept": "application/csv",
            },
        )
        started = time.monotonic()
        stage, reason = "headers", None
        with self.lock:
            self.upstream_active += 1
        try:
            try:
                with build_opener(NoRedirect()).open(request, timeout=timeout) as response:
                    stage = "body"
                    body = read(response)
            except HTTPError as error:
                error.close()
                reason = "http"
                raise ValueError("Standby query failed") from None
            stage = "decode"
            return decode(body)
        except Exception as error:
            if reason is None:
                underlying = error.reason if isinstance(error, URLError) else error
                if isinstance(error, ResponseLimit):
                    reason = "response_limit"
                elif isinstance(underlying, TimeoutError):
                    reason = "timeout"
                elif isinstance(error, (URLError, OSError, HTTPException)):
                    reason = "transport"
                elif isinstance(error, (ValueError, KeyError, csv.Error, OverflowError)):
                    reason = "invalid_response"
                else:
                    reason = "unexpected"
            with self.lock:
                self.upstream_failures[stage, reason] += 1
            raise
        finally:
            elapsed = max(0.0, time.monotonic() - started)
            with self.lock:
                self.upstream_active -= 1
                self.upstream_attempts += 1
                self.upstream_seconds += elapsed

    def get(self, path: str) -> tuple[int, object]:
        """Handle approved public routes and discard all upstream error details."""
        route = urlsplit(path)
        # These routes read only packaged data, so they never query the standby.
        fixed = {
            "/anonymous/v1/measurements": lambda: {"measurements": sorted(MEASUREMENTS)},
            "/anonymous/v1/sensors": lambda: {"sensors": sensor_identities(self.alias_key)},
        }
        standby = self.routes.get(route.path)
        if route.path not in fixed and standby is None:
            return 404, {"error": "Unknown endpoint"}
        if not self.admit():
            return 429, {"error": "Request capacity reached; retry shortly"}
        if standby is None:
            if route.query:
                return 400, {"error": "This endpoint takes no parameters"}
            return 200, fixed[route.path]()
        try:
            run = standby.prepare(route.query)
        except (ValueError, OverflowError):
            return 400, {"error": standby.guidance}
        if not standby.slots.acquire(blocking=False):
            return 429, {"error": "Query capacity reached; retry shortly"}
        try:
            return 200, run()
        except (
            HTTPError,
            URLError,
            HTTPException,
            TimeoutError,
            OSError,
            ValueError,
            KeyError,
            csv.Error,
            OverflowError,
        ):
            return 502, {
                "error": "Standby query unavailable; retry or select a smaller time window"
            }
        finally:
            standby.slots.release()


def handler_for(api: PublicAPI) -> type[BaseHTTPRequestHandler]:
    """Create handlers that never log client queries or upstream credentials."""

    class Handler(BaseHTTPRequestHandler):
        """Expose health and metrics internally, and four public read routes."""

        def setup(self) -> None:
            """Set an idle socket timeout before parsing request headers."""
            self.request.settimeout(70)
            super().setup()

        def log_message(self, format: str, *args: object) -> None:
            """Suppress default URL-bearing access logs."""

        def respond(
            self, status: int, body: bytes, content_type: str = "application/json"
        ) -> None:
            """Send one bounded response with anonymous browser access enabled."""
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if status == 429:
                self.send_header("Retry-After", "5")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            """Serve process health, private metrics, or a sanitized API response."""
            if self.path == "/healthz":
                self.respond(200, b'{"status":"ok"}')
                return
            if self.path == "/metrics":
                self.respond(200, api.metrics(), "text/plain; version=0.0.4")
                return
            status, body = api.get(self.path)
            api.record(status)
            self.respond(status, json.dumps(body, allow_nan=False).encode())

        def do_POST(self) -> None:
            """Reject every mutation and raw Flux request without reading its body."""
            api.record(405)
            self.respond(405, b'{"error":"Only GET is supported"}')

        do_PUT = do_POST
        do_DELETE = do_POST
        do_PATCH = do_POST

    return Handler


def main() -> None:
    """Start the public API with only its dedicated read-only Secret."""
    api = PublicAPI(os.environ["INFLUX_PUBLIC_TOKEN"], os.environ["SENSOR_ALIAS_KEY"].encode())
    server = ThreadingHTTPServer(("0.0.0.0", 8080), handler_for(api))
    server.daemon_threads = True
    server.serve_forever()


if __name__ == "__main__":
    main()
