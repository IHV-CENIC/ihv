"""Behavior of the long-running PurpleAir sync service."""

from __future__ import annotations

import ast
import json
import os
import queue
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Any

import pytest

from sensors.purpleair import service

ROOT = Path(__file__).resolve().parents[3]
_ENVIRONMENT = {**os.environ, "PYTHONPATH": str(ROOT)}
_SERVICE = [sys.executable, "-m", "sensors.purpleair.service"]


def _event(line: str) -> str | None:
    """Return the event name of a service log line, or None for child output."""

    try:
        record = json.loads(line)
    except json.JSONDecodeError:
        return None
    return record.get("event") if isinstance(record, dict) else None


@dataclass
class RunningService:
    """A service subprocess, the output lines read so far, and its HTTP port."""

    process: subprocess.Popen[str]
    lines: queue.Queue[str] = field(default_factory=queue.Queue)
    seen: list[str] = field(default_factory=list)
    port: int = 0

    def next_line(
        self, matches: Callable[[str], bool], name: str, timeout: float = 10.0
    ) -> str:
        """Return the next output line that matches, and keep every line read in ``seen``."""

        deadline = time.monotonic() + timeout
        while (left := deadline - time.monotonic()) > 0:
            try:
                line = self.lines.get(timeout=left)
            except queue.Empty:
                break
            self.seen.append(line)
            if matches(line):
                return line
        raise AssertionError(f"no {name} within {timeout} seconds")

    def next_event(self, event: str, timeout: float = 10.0) -> dict[str, Any]:
        """Return the next service log record of this event."""

        line = self.next_line(lambda text: _event(text) == event, f"{event} event", timeout)
        return dict(json.loads(line))

    def get(self, path: str) -> tuple[int, str]:
        """Return the HTTP status and body of a GET request to the service."""

        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{self.port}{path}", timeout=5
            ) as reply:
                return reply.status, reply.read().decode()
        except urllib.error.HTTPError as error:
            return error.code, error.read().decode()


def _read_lines(stream: IO[str], lines: queue.Queue[str]) -> None:
    with stream:
        for line in stream:
            lines.put(line.rstrip("\n"))


@contextmanager
def _service(*args: str, child: list[str]) -> Iterator[RunningService]:
    """Start the service with a test cycle command, and stop it at the end."""

    process = subprocess.Popen(
        [*_SERVICE, "--port", "0", *args, "--", *child],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        env=_ENVIRONMENT,
    )
    running = RunningService(process)
    assert process.stdout is not None
    reader = threading.Thread(
        target=_read_lines, args=(process.stdout, running.lines), daemon=True
    )
    reader.start()
    try:
        running.port = int(running.next_event("started")["port"])
        yield running
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=10)
        reader.join(timeout=5)


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [*_SERVICE, *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
        env=_ENVIRONMENT,
    )


def _python(code: str) -> list[str]:
    return [sys.executable, "-c", code]


def _child_that_records_sigterm(marker: Path) -> list[str]:
    """Return a cycle command that writes TERM to ``marker`` at SIGTERM and exits 143.

    The command sleeps 60 s in short parts. A SIGTERM that arrives before one long sleep starts
    runs the handler only after that sleep ends.
    """

    return _python(
        "import signal, sys, time\n"
        f"def stop(*_):\n    open({str(marker)!r}, 'w').write('TERM')\n    sys.exit(143)\n"
        "signal.signal(signal.SIGTERM, stop)\n"
        "print('cycle started', flush=True)\n"
        "for _ in range(600):\n    time.sleep(0.1)\n"
    )


def _metric(body: str, name: str) -> str | None:
    """Return the value of one metric sample line, or None when the line is absent."""

    for line in body.splitlines():
        if line.startswith(name + " "):
            return line.split(" ", 1)[1]
    return None


def _survivor_report(beat: str, child_ids: Path) -> str:
    """Describe a grandchild that still beats after the group SIGKILL, for the CI log."""

    try:
        _, pid, group = ast.literal_eval(beat)
    except (SyntaxError, ValueError):
        return f"beat {beat!r} moved on after the group SIGKILL"
    try:
        status = Path(f"/proc/{pid}/status").read_text().splitlines()
        state = " ".join(line for line in status if line.startswith(("State:", "PPid:")))
    except OSError as error:
        state = f"/proc/{pid}/status: {type(error).__name__}"
    return (
        f"grandchild {pid} in group {group} still ran after the group SIGKILL. "
        f"Cycle child (PID, group): {child_ids.read_text()}. {state}"
    )


def _stop(running: RunningService, timeout: float = 10.0) -> int:
    running.process.send_signal(signal.SIGTERM)
    return running.process.wait(timeout=timeout)


def test_service_runs_a_cycle_at_start_and_reports_its_success() -> None:
    """Run one cycle at once, keep its output in the log, and publish success metrics."""

    with _service(
        "--interval-seconds",
        "600",
        "--timeout-seconds",
        "5",
        child=_python("print('cycle ran')"),
    ) as running:
        cycle = running.next_event("cycle")
        assert cycle["result"] == "success"
        assert cycle["exitCode"] == 0
        assert "cycle ran" in running.seen

        status, body = running.get("/metrics")
        assert status == 200
        assert _metric(body, 'ihv_purpleair_sync_cycles_total{result="success"}') == "1"
        assert _metric(body, 'ihv_purpleair_sync_cycles_total{result="failure"}') == "0"
        assert _metric(body, "ihv_purpleair_sync_last_exit_code") == "0"
        last_success = _metric(body, "ihv_purpleair_sync_last_success_timestamp_seconds")
        assert last_success is not None and abs(float(last_success) - time.time()) < 30
        assert running.get("/livez")[0] == 200
        assert _stop(running) == 0


def test_failed_cycle_counts_a_failure_and_publishes_no_success_time() -> None:
    """Keep running after a failed cycle, and report no success it did not have."""

    with _service(
        "--interval-seconds",
        "600",
        "--timeout-seconds",
        "5",
        child=_python("raise SystemExit(3)"),
    ) as running:
        cycle = running.next_event("cycle")
        assert cycle["result"] == "failure"
        assert cycle["exitCode"] == 3
        status, body = running.get("/metrics")
        assert status == 200
        assert _metric(body, 'ihv_purpleair_sync_cycles_total{result="failure"}') == "1"
        assert _metric(body, "ihv_purpleair_sync_last_exit_code") == "3"
        assert _metric(body, "ihv_purpleair_sync_last_success_timestamp_seconds") is None
        assert running.get("/livez")[0] == 200
        assert _stop(running) == 0


def test_cycle_past_its_time_limit_gets_sigterm(tmp_path: Path) -> None:
    """End a stuck cycle with SIGTERM at its limit and count it as a timeout."""

    marker = tmp_path / "term.txt"
    with _service(
        "--interval-seconds",
        "600",
        "--timeout-seconds",
        "3",
        child=_child_that_records_sigterm(marker),
    ) as running:
        cycle = running.next_event("cycle", timeout=30)
        assert cycle["result"] == "timeout"
        assert cycle["exitCode"] == 143
        assert cycle["durationSeconds"] < 15
        assert marker.read_text() == "TERM"
        _, body = running.get("/metrics")
        assert _metric(body, 'ihv_purpleair_sync_cycles_total{result="timeout"}') == "1"
        assert _stop(running) == 0


def test_cycle_that_ignores_sigterm_is_killed_with_the_processes_it_started(
    tmp_path: Path,
) -> None:
    """SIGKILL the cycle's process group after the grace, so no process in it keeps running."""

    beat = tmp_path / "beat.txt"
    child_ids = tmp_path / "child.txt"
    grandchild = tmp_path / "grandchild.py"
    # Each beat carries the grandchild's PID and group, so a failure names its group.
    grandchild.write_text(
        "import os, time\n"
        "end = time.time() + 30\n"
        "while time.time() < end:\n"
        "    ids = (time.time(), os.getpid(), os.getpgid(0))\n"
        f"    open({str(beat)!r}, 'w').write(repr(ids))\n"
        "    time.sleep(0.05)\n"
    )
    child = _python(
        "import os, signal, subprocess, sys, time\n"
        "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
        f"open({str(child_ids)!r}, 'w').write(repr((os.getpid(), os.getpgid(0))))\n"
        f"subprocess.Popen([sys.executable, {str(grandchild)!r}])\n"
        "time.sleep(60)\n"
    )
    with _service(
        "--interval-seconds",
        "600",
        "--timeout-seconds",
        "3",
        "--term-grace-seconds",
        "1",
        child=child,
    ) as running:
        cycle = running.next_event("cycle", timeout=30)
        assert cycle["result"] == "timeout"
        assert cycle["exitCode"] == 128 + signal.SIGKILL
        assert cycle["durationSeconds"] < 15
        time.sleep(0.2)
        last_beat = beat.read_text()
        time.sleep(0.5)
        later_beat = beat.read_text()
        assert later_beat == last_beat, _survivor_report(later_beat, child_ids)
        assert _stop(running) == 0


def test_sigterm_during_a_cycle_stops_the_cycle_and_exits_zero(tmp_path: Path) -> None:
    """Forward SIGTERM to a running cycle, so a planned restart leaves no failed exit."""

    marker = tmp_path / "term.txt"
    with _service(
        "--interval-seconds",
        "600",
        "--timeout-seconds",
        "300",
        child=_child_that_records_sigterm(marker),
    ) as running:
        running.next_line(lambda line: line == "cycle started", "cycle output")
        started = time.monotonic()
        assert _stop(running) == 0
        assert time.monotonic() - started < 10
        assert marker.read_text() == "TERM"
        assert running.next_event("cycle")["result"] == "stopped"


def test_later_cycles_start_at_interval_boundaries() -> None:
    """Start each later cycle at the next wall-clock multiple of the interval."""

    with _service(
        "--interval-seconds", "2", "--timeout-seconds", "1", child=_python("pass")
    ) as running:
        running.next_event("cycle")
        second = running.next_event("cycle_started", timeout=5)
        assert second["scheduledAt"] % 2 == 0
        assert 0 <= second["startedAt"] - second["scheduledAt"] < 1.5
        assert _stop(running) == 0


def test_liveness_needs_recent_loop_progress() -> None:
    """Pass the check up to the limit after the last loop progress, and fail it after that."""

    state = service.ServiceState(started_at=1000.0)
    state.heartbeat(now=1000.0)
    assert state.is_live(now=1000.0 + service.LIVENESS_LIMIT_SECONDS)
    assert not state.is_live(now=1000.0 + service.LIVENESS_LIMIT_SECONDS + 1)


@pytest.mark.parametrize(("service_pid", "killed"), [(1, True), (4242, False)])
def test_leftover_process_is_killed_only_when_the_service_is_pid_1(
    monkeypatch: pytest.MonkeyPatch, service_pid: int, killed: bool
) -> None:
    """Kill a process that outlived its cycle in the container, and never outside it."""

    # One live adopted child, then one exited child after the kill, then no child.
    replies: list[tuple[int, int] | type[ChildProcessError]] = [
        (0, 0),
        (77, 9),
        ChildProcessError,
    ]
    waits: list[int] = []
    kills: list[tuple[int, int]] = []

    def waitpid(pid: int, options: int) -> tuple[int, int]:
        assert pid == -1
        waits.append(options)
        reply = replies.pop(0)
        if not isinstance(reply, tuple):
            raise reply()
        return reply

    monkeypatch.setattr(service.os, "waitpid", waitpid)
    monkeypatch.setattr(service.os, "getpid", lambda: service_pid)
    monkeypatch.setattr(service.os, "kill", lambda pid, signum: kills.append((pid, signum)))

    service._stop_leftovers()

    if killed:
        assert kills == [(-1, signal.SIGKILL)]
        assert waits == [os.WNOHANG, 0, 0]
    else:
        assert kills == []
        assert waits == [os.WNOHANG]


@pytest.mark.parametrize(
    "args",
    [
        ["--interval-seconds", "0", "--", "true"],
        ["--timeout-seconds", "0", "--", "true"],
        ["--term-grace-seconds", "0", "--", "true"],
        ["--interval-seconds", "600"],
    ],
)
def test_service_rejects_a_bad_command_line(args: list[str]) -> None:
    """Refuse a zero interval, time limit, or grace, or a missing cycle command."""

    assert _run_cli(*args).returncode == 2


def test_cycle_command_that_cannot_start_counts_as_a_failure(tmp_path: Path) -> None:
    """Keep the loop alive when the cycle command is missing, and report the failed cycle."""

    missing = str(tmp_path / "missing-command")
    with _service(
        "--interval-seconds", "600", "--timeout-seconds", "5", child=[missing]
    ) as running:
        cycle = running.next_event("cycle")
        assert cycle["result"] == "failure"
        assert cycle["exitCode"] is None
        assert cycle["error"] == "FileNotFoundError"
        assert running.get("/livez")[0] == 200
        assert _stop(running) == 0


def test_service_help_exits_zero() -> None:
    """Answer --help, which the collector image build runs as an import check."""

    result = _run_cli("--help")
    assert result.returncode == 0, result.stderr
    assert "--term-grace-seconds" in result.stdout
