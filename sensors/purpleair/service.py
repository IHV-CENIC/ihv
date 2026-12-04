"""Run the one-shot PurpleAir sync on a fixed interval as a long-running service.

The service runs one cycle at start, then one at each wall-clock multiple of the interval, 10
minutes by default. Each cycle is a child process. In Kubernetes the child is the
failure-logging wrapper around ``python -m sensors.purpleair.sync``, so each failed cycle keeps
its own S3 bundle. The service serves Prometheus metrics at ``/metrics`` and a liveness check
at ``/livez``. ``SIGTERM`` stops the loop, sends ``SIGTERM`` to a running cycle, and exits 0.

Usage: python -m sensors.purpleair.service [--interval-seconds N] [--timeout-seconds N]
[--term-grace-seconds N] [--port N] -- COMMAND...
"""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import os
import signal
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import FrameType
from typing import Any, Literal, get_args

# /livez fails when the loop has made no progress for this long. A failed cycle does not fail
# it, because a restart cannot repair an outside outage.
LIVENESS_LIMIT_SECONDS = 120
# The loop records progress at each step: every second while it waits for the next cycle, and
# every 0.2 seconds while a cycle runs.
_WAIT_STEP_SECONDS = 1.0
_POLL_SECONDS = 0.2
Result = Literal["success", "failure", "timeout", "stopped"]
_RESULTS: tuple[Result, ...] = get_args(Result)
_PREFIX = "ihv_purpleair_sync"


@dataclass(frozen=True)
class CycleCommand:
    """The command that each cycle runs, and the limits that stop it."""

    argv: tuple[str, ...]
    limit_seconds: int
    term_grace_seconds: int


@dataclass
class StopFlag:
    """A stop request from the signal handler.

    The handler only sets an attribute. A handler that takes a lock, as ``threading.Event.set``
    does, can deadlock when the signal arrives while the main thread holds that lock.
    """

    requested: bool = False


@dataclass
class ServiceState:
    """Loop progress and cycle outcomes, which the HTTP thread reads."""

    started_at: float
    counts: dict[str, int] = field(default_factory=lambda: dict.fromkeys(_RESULTS, 0))
    last_attempt: float | None = None
    last_success: float | None = None
    last_duration: float | None = None
    last_exit_code: int | None = None
    _progress: float = 0.0
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def heartbeat(self, now: float) -> None:
        """Record loop progress at monotonic time ``now``."""

        with self._lock:
            self._progress = now

    def is_live(self, now: float) -> bool:
        """Return whether the loop made progress within the liveness limit."""

        with self._lock:
            return now - self._progress <= LIVENESS_LIMIT_SECONDS

    def record(
        self, result: Result, exit_code: int | None, started: float, ended: float
    ) -> None:
        """Record one finished cycle. ``started`` and ``ended`` are wall-clock seconds."""

        with self._lock:
            self.counts[result] += 1
            self.last_attempt = started
            self.last_duration = ended - started
            self.last_exit_code = exit_code
            if result == "success":
                self.last_success = ended

    def metrics(self) -> str:
        """Return the Prometheus text exposition of the current state."""

        with self._lock:
            lines = [
                f"# HELP {_PREFIX}_cycles_total Finished cycles by result.",
                f"# TYPE {_PREFIX}_cycles_total counter",
                *(
                    f'{_PREFIX}_cycles_total{{result="{r}"}} {self.counts[r]}'
                    for r in _RESULTS
                ),
            ]
            gauges: list[tuple[str, str, float | int | None]] = [
                (
                    "service_start_timestamp_seconds",
                    "Start time of this process.",
                    self.started_at,
                ),
                (
                    "last_attempt_timestamp_seconds",
                    "Start time of the last cycle.",
                    self.last_attempt,
                ),
                (
                    "last_success_timestamp_seconds",
                    "End time of the last successful cycle in this process.",
                    self.last_success,
                ),
                ("last_duration_seconds", "Duration of the last cycle.", self.last_duration),
                (
                    "last_exit_code",
                    "Exit code of the last cycle that exited.",
                    self.last_exit_code,
                ),
            ]
        for name, help_text, value in gauges:
            if value is None:
                continue
            text = str(value) if isinstance(value, int) else f"{value:.3f}"
            lines += [
                f"# HELP {_PREFIX}_{name} {help_text}",
                f"# TYPE {_PREFIX}_{name} gauge",
                f"{_PREFIX}_{name} {text}",
            ]
        return "\n".join(lines) + "\n"


def next_boundary(now: float, interval: int) -> int:
    """Return the first wall-clock multiple of ``interval`` after ``now``."""

    return (math.floor(now / interval) + 1) * interval


def _emit(record: dict[str, Any]) -> None:
    print(json.dumps(record, separators=(",", ":")), flush=True)


def _run_cycle(
    cycle: CycleCommand, scheduled: float, state: ServiceState, stop: StopFlag
) -> None:
    """Run one cycle to its end, its time limit, or a stop request, and record the result."""

    wall_start = time.time()
    _emit({"event": "cycle_started", "scheduledAt": scheduled, "startedAt": wall_start})
    try:
        # A new session lets SIGKILL reach the processes that the cycle starts in its group.
        process = subprocess.Popen(cycle.argv, start_new_session=True)
    except OSError as error:
        _finish_cycle(
            state, "failure", None, scheduled, wall_start, error=type(error).__name__
        )
        return
    clock_start = time.monotonic()
    reason: Result | None = None
    term_sent: float | None = None
    status: int | None = None
    while status is None:
        try:
            status = process.wait(timeout=_POLL_SECONDS)
            break
        except subprocess.TimeoutExpired:
            pass
        now = time.monotonic()
        state.heartbeat(now)
        if term_sent is not None:
            if now - term_sent >= cycle.term_grace_seconds:
                _kill_group(process.pid)
                status = process.wait()
            continue
        if stop.requested:
            reason = "stopped"
        elif now - clock_start >= cycle.limit_seconds:
            reason = "timeout"
        if reason is not None:
            # SIGTERM goes only to the direct child. The failure wrapper forwards it to the
            # sync and then saves the log.
            process.terminate()
            term_sent = now
    _stop_leftovers()
    result = reason or ("success" if status == 0 else "failure")
    _finish_cycle(state, result, _exit_status(status), scheduled, wall_start)


def _kill_group(group: int) -> None:
    # As in the failure wrapper: macOS can refuse a signal to a group whose leader just exited.
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(group, signal.SIGKILL)


def _stop_leftovers() -> None:
    """Reap the processes that the service adopted, and SIGKILL those that still run.

    In the container the service is PID 1, so a process that outlives its cycle becomes a child
    of the service. The failure wrapper runs the sync in a separate session, which the group
    SIGKILL cannot reach. The service starts no other process, so a live child here belongs to
    a finished cycle and would overlap the next one. Outside a container the service is not
    PID 1 and adopts no process.
    """

    while True:
        try:
            pid, _ = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            return
        if pid == 0:
            break
    if os.getpid() != 1:
        return
    _emit({"event": "leftover_killed"})
    # From PID 1, -1 reaches only the other processes in this container's PID namespace.
    os.kill(-1, signal.SIGKILL)
    with contextlib.suppress(ChildProcessError):
        while True:
            os.waitpid(-1, 0)


def _exit_status(status: int) -> int:
    """Return the exit status as a container reports it: 128 plus the signal for a signal."""

    return status if status >= 0 else 128 - status


def _finish_cycle(
    state: ServiceState,
    result: Result,
    exit_code: int | None,
    scheduled: float,
    started: float,
    error: str | None = None,
) -> None:
    """Record a finished cycle and write its log line."""

    ended = time.time()
    state.record(result, exit_code, started, ended)
    state.heartbeat(time.monotonic())
    record: dict[str, Any] = {
        "event": "cycle",
        "result": result,
        "exitCode": exit_code,
        "scheduledAt": scheduled,
        "startedAt": started,
        "durationSeconds": round(ended - started, 3),
    }
    if error is not None:
        record["error"] = error
    _emit(record)


def run(cycle: CycleCommand, interval: int, state: ServiceState, stop: StopFlag) -> None:
    """Run cycles until a stop request: one at once, then one at each interval boundary."""

    scheduled: float = time.time()
    while not stop.requested:
        _run_cycle(cycle, scheduled, state, stop)
        scheduled = next_boundary(time.time(), interval)
        while not stop.requested and (remaining := scheduled - time.time()) > 0:
            state.heartbeat(time.monotonic())
            time.sleep(min(remaining, _WAIT_STEP_SECONDS))


def _handler(state: ServiceState) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 - the http.server interface names this method.
            if self.path == "/metrics":
                status, body = 200, state.metrics()
                content_type = "text/plain; version=0.0.4; charset=utf-8"
            elif self.path == "/livez":
                live = state.is_live(time.monotonic())
                status, body = (
                    (200, "ok\n") if live else (503, "loop stopped making progress\n")
                )
                content_type = "text/plain; charset=utf-8"
            else:
                status, body, content_type = 404, "not found\n", "text/plain; charset=utf-8"
            data = body.encode()
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            """Keep probe and scrape requests out of the container log."""

    return Handler


def _parse(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--interval-seconds", type=int, default=600)
    parser.add_argument("--timeout-seconds", type=int, default=300)
    parser.add_argument("--term-grace-seconds", type=int, default=50)
    parser.add_argument("--port", type=int, default=8080)
    split = argv.index("--") if "--" in argv else len(argv)
    args = parser.parse_args(argv[:split])
    args.command = argv[split + 1 :]
    if not args.command:
        parser.error("give the cycle command after --")
    if min(args.interval_seconds, args.timeout_seconds, args.term_grace_seconds) < 1:
        parser.error("each --*-seconds value must be at least 1")
    return args


def main(argv: list[str] | None = None) -> int:
    """Serve metrics and run cycles until SIGTERM or SIGINT, then return 0."""

    args = _parse(list(sys.argv[1:] if argv is None else argv))
    state = ServiceState(started_at=time.time())
    state.heartbeat(time.monotonic())
    stop = StopFlag()
    cycle = CycleCommand(tuple(args.command), args.timeout_seconds, args.term_grace_seconds)

    def request_stop(_signum: int, _frame: FrameType | None) -> None:
        stop.requested = True

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    server = ThreadingHTTPServer(("", args.port), _handler(state))
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    _emit(
        {
            "event": "started",
            "port": server.server_address[1],
            "intervalSeconds": args.interval_seconds,
            "timeoutSeconds": args.timeout_seconds,
            "termGraceSeconds": args.term_grace_seconds,
            "command": args.command,
        }
    )
    try:
        run(cycle, args.interval_seconds, state, stop)
    finally:
        server.shutdown()
        server.server_close()
    _emit({"event": "stopped"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
