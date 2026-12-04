#!/usr/bin/env python3
"""Run a child command with Python-native failure logging.

The wrapper is used by lightweight Python images that do not carry ``kubectl`` or the AWS CLI.
It owns child-process stream mirroring and temporary bundle cleanup, while
``failure_log_python_commands`` owns target resolution and package-mode helper invocation.
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path
from types import FrameType
from typing import Any, TextIO

from k8s.failure_logging import failure_log_python_commands as _failure_log_commands


# Kubernetes sends SIGTERM only to the container's main process, then SIGKILL after the Pod's
# grace period. These limits let the wrapper reach its upload before that SIGKILL.
_DEFAULT_TERM_GRACE_SECONDS = 10
_OUTPUT_READER_WAIT_SECONDS = 2.0
_POLL_SECONDS = 0.1
_FORWARDED_SIGNALS = (signal.SIGTERM, signal.SIGINT)
# FAILURE_LOG_HIDE_S3_KEYS=1 removes these keys from the command. The upload keeps them.
_S3_KEY_NAMES = ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY")
_SignalHandler = Callable[[int, FrameType | None], Any] | int | None


def _term_grace_seconds() -> int:
    """Return FAILURE_LOG_TERM_GRACE_SECONDS, or 10 unless it has 1 to 5 digits."""

    value = os.environ.get("FAILURE_LOG_TERM_GRACE_SECONDS", "")
    return int(value) if re.fullmatch(r"[0-9]{1,5}", value) else _DEFAULT_TERM_GRACE_SECONDS


def _command_environment() -> dict[str, str] | None:
    """Return the command's environment, without the S3 keys if FAILURE_LOG_HIDE_S3_KEYS=1.

    None gives the command the wrapper's own environment.
    """

    if os.environ.get("FAILURE_LOG_HIDE_S3_KEYS") != "1":
        return None
    return {name: value for name, value in os.environ.items() if name not in _S3_KEY_NAMES}


def _kill_process_group(process: subprocess.Popen[str]) -> None:
    """Send SIGKILL to the command and to the children in its process group."""

    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(process.pid, signal.SIGKILL)


class _TerminationForwarder:
    """Forward the first SIGTERM or SIGINT to the command and record when it arrived.

    While active, these signals do not end the wrapper, so the wrapper can still persist the
    log after the command stops. Later signals do nothing, as in the rclone wrapper.
    """

    def __init__(self) -> None:
        self.received: tuple[int, float] | None = None
        self._process: subprocess.Popen[str] | None = None
        self._forwarded = False
        self._previous: dict[int, _SignalHandler] = {}

    def __enter__(self) -> _TerminationForwarder:
        if threading.current_thread() is threading.main_thread():
            for signum in _FORWARDED_SIGNALS:
                # A signal that the caller ignores, such as SIGINT in a background job, stays
                # ignored.
                if signal.getsignal(signum) != signal.SIG_IGN:
                    self._previous[signum] = signal.signal(signum, self._receive)
        return self

    def __exit__(self, *_exc: object) -> None:
        for signum, previous in self._previous.items():
            signal.signal(signum, signal.SIG_DFL if previous is None else previous)

    def attach(self, process: subprocess.Popen[str]) -> None:
        """Set the command, and forward a signal that arrived before it started."""
        self._process = process
        self._forward()

    def seconds_since_signal(self) -> float | None:
        """Return the seconds since the first signal, or None before any signal."""
        return None if self.received is None else time.monotonic() - self.received[1]

    def _receive(self, signum: int, _frame: object) -> None:
        """Record the first signal and send it to the original application."""
        if self.received is None:
            self.received = (signum, time.monotonic())
            self._forward()

    def _forward(self) -> None:
        if self.received is None or self._process is None or self._forwarded:
            return
        self._forwarded = True
        self._process.send_signal(self.received[0])


def _wait_for_command(
    process: subprocess.Popen[str],
    readers: list[threading.Thread],
    termination: _TerminationForwarder,
) -> int:
    """Wait for the command and its output readers, with limits after a signal.

    Without a signal, wait as long as the command and its output take. After a signal, kill the
    command's process group if the command still runs after the grace.

    Args:
        process: The running command, started in its own process group.
        readers: The stdout and stderr relay threads.
        termination: The active signal forwarder.

    Returns:
        The command's exit status, or 128 plus the signal that ended it.
    """

    grace = _term_grace_seconds()
    while process.poll() is None:
        elapsed = termination.seconds_since_signal()
        if elapsed is not None and elapsed >= grace:
            _kill_process_group(process)
        with contextlib.suppress(subprocess.TimeoutExpired):
            process.wait(timeout=_POLL_SECONDS)
    _wait_for_readers(process, readers, termination)
    # Popen uses negative signals. Container exit status uses 128 plus the signal.
    return 128 - process.returncode if process.returncode < 0 else process.returncode


def _wait_for_readers(
    process: subprocess.Popen[str],
    readers: list[threading.Thread],
    termination: _TerminationForwarder,
) -> None:
    """Wait for the output readers, and stop children that keep the output open after a signal.

    The readers get 2 seconds after both the signal and the command's exit. Then the wrapper
    kills the process group one time, so the pipes close and the readers write the retained
    tail. A child that left the group can keep a pipe open. After 2 more seconds the wrapper
    stops waiting, and that stream keeps only what its reader already wrote.

    Args:
        process: The exited command.
        readers: The stdout and stderr relay threads.
        termination: The active signal forwarder.
    """

    exited = time.monotonic()
    killed_at: float | None = None
    while alive := [reader for reader in readers if reader.is_alive()]:
        elapsed = termination.seconds_since_signal()
        now = time.monotonic()
        if killed_at is not None and now - killed_at >= _OUTPUT_READER_WAIT_SECONDS:
            return
        if (
            killed_at is None
            and elapsed is not None
            and min(elapsed, now - exited) >= _OUTPUT_READER_WAIT_SECONDS
        ):
            _kill_process_group(process)
            killed_at = now
        alive[0].join(_POLL_SECONDS)


def _run_command(
    command: list[str],
    stdout_log: Path,
    stderr_log: Path,
    max_bytes: int,
    secrets: tuple[str, ...],
    termination: _TerminationForwarder,
) -> int:
    """Run the command, mirror and retain its output, and wait for it.

    Args:
        command: The command to run.
        stdout_log: Retained stdout path.
        stderr_log: Retained stderr path.
        max_bytes: Tail byte limit for each stream. Zero keeps all output.
        secrets: Environment values to remove from the retained tail.
        termination: The active signal forwarder.

    Returns:
        The command's exit status, or 128 plus the signal that ended it.
    """

    # A separate process group lets the wrapper stop children that keep the output open.
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
        start_new_session=True,
        env=_command_environment(),
    )
    termination.attach(process)
    readers = [
        threading.Thread(
            target=_relay_stream,
            args=(stream, mirror, path, max_bytes, secrets),
            daemon=True,
        )
        for stream, mirror, path in zip(
            (process.stdout, process.stderr),
            (sys.stdout, sys.stderr),
            (stdout_log, stderr_log),
            strict=True,
        )
    ]
    for reader in readers:
        reader.start()
    # Each reader closes its own stream. A reader that outlives the wait, because a child left
    # the group, closes its stream when that child exits.
    return _wait_for_command(process, readers, termination)


def _usage() -> None:
    """Print the command-line usage error to stderr."""

    print(
        "Usage: run_with_python_failure_logging.py -- <command> [args...]",
        file=sys.stderr,
    )


def _relay_stream(
    source: TextIO,
    mirror: TextIO,
    output_path: Path,
    max_bytes: int = 0,
    secrets: tuple[str, ...] = (),
) -> None:
    """Mirror live output, retain an optional bounded, redacted UTF-8 tail, then close source.

    Args:
        source: Child stdout or stderr.
        mirror: Original live output destination.
        output_path: Diagnostic artifact path.
        max_bytes: Tail byte limit. Zero retains the original unlimited capture.
        secrets: Environment values to remove from the retained tail.
    """
    with source:
        if not max_bytes:
            with output_path.open("w", encoding="utf-8") as handle:
                for chunk in iter(source.readline, ""):
                    mirror.write(chunk)
                    mirror.flush()
                    handle.write(chunk)
                    handle.flush()
            return

        # Extra context keeps a secret whole when it crosses the retained tail edge.
        context = max((len(value.encode()) for value in secrets), default=0)
        tail = bytearray()
        for chunk in iter(lambda: source.readline(8192), ""):
            mirror.write(chunk)
            mirror.flush()
            tail.extend(chunk.encode("utf-8"))
            del tail[: max(0, len(tail) - max_bytes - context)]
        text = tail.decode("utf-8", errors="ignore")
        for value in secrets:
            text = text.replace(value, "[REDACTED]")
        retained = text.encode("utf-8")[-max_bytes:].decode("utf-8", errors="ignore")
        output_path.write_text(retained, encoding="utf-8")


def _write_bundle_metadata(
    bundle_dir: Path,
    argv: list[str],
    exit_code: int,
    target: _failure_log_commands.FailureLogTarget,
    max_bytes: int = 0,
    secrets: tuple[str, ...] = (),
    received_signal: int | None = None,
) -> None:
    """Write metadata describing the wrapped command into the temporary bundle.

    Args:
        bundle_dir: Temporary bundle directory.
        argv: Child command arguments.
        exit_code: Child command exit status.
        target: Resolved Kubernetes capture target.
        max_bytes: Optional byte limit for each retained stream.
        secrets: Environment values removed from command metadata.
        received_signal: The first SIGTERM or SIGINT the wrapper received, if any.
    """

    command = " ".join(argv)
    for value in secrets:
        command = command.replace(value, "[REDACTED]")
    metadata_path = bundle_dir / "wrapped-command.env"
    metadata_path.write_text(
        "\n".join(
            [
                f"namespace={target.namespace}",
                f"resource_type={target.resource_type}",
                f"resource_name={target.resource_name}",
                f"exit_code={exit_code}",
                f"command={command}",
            ]
            + ([f"log_max_bytes={max_bytes}"] if max_bytes else [])
            + ([f"received_signal={received_signal}"] if received_signal else [])
        )
        + "\n",
        encoding="utf-8",
    )


def main(argv: list[str] | None = None) -> int:
    """Run the wrapped command and persist diagnostics on failure.

    Args:
        argv: Optional argument vector. Defaults to ``sys.argv[1:]``.

    Returns:
        The wrapped command's exit code, or ``2`` for wrapper usage errors.
    """

    args = list(sys.argv[1:] if argv is None else argv)
    if not args or "--" not in args:
        _usage()
        return 2

    separator = args.index("--")
    command = args[separator + 1 :]
    if not command:
        _usage()
        return 2

    try:
        max_bytes = int(os.environ.get("PERSIST_LOG_MAX_BYTES", "0"))
        if max_bytes < 0:
            raise ValueError
        names = os.environ.get("PERSIST_LOG_REDACT_ENV", "").split(",")
        secrets = tuple(
            sorted(
                {os.environ[name.strip()] for name in names if os.environ.get(name.strip())},
                key=len,
                reverse=True,
            )
        )
        if secrets and not max_bytes:
            raise ValueError
    except ValueError:
        print(
            "PERSIST_LOG_MAX_BYTES must be a nonnegative integer and positive for redaction.",
            file=sys.stderr,
        )
        return 2

    helper_timeout = os.environ.get("PERSIST_HELPER_TIMEOUT_SECONDS")
    if helper_timeout:
        try:
            if not 0 < float(helper_timeout) < float("inf"):
                raise ValueError
        except ValueError:
            print(
                "PERSIST_HELPER_TIMEOUT_SECONDS must be finite and positive.", file=sys.stderr
            )
            return 2

    bundle_dir = Path(tempfile.mkdtemp(prefix="ihv-python-failure-logs-"))
    stdout_log = bundle_dir / "stdout.log"
    stderr_log = bundle_dir / "stderr.log"

    with _TerminationForwarder() as termination:
        exit_code = _run_command(
            command, stdout_log, stderr_log, max_bytes, secrets, termination
        )
        try:
            target = _failure_log_commands.FailureLogTarget.from_environment()
            received_signal = termination.received[0] if termination.received else None
            _write_bundle_metadata(
                bundle_dir, command, exit_code, target, max_bytes, secrets, received_signal
            )
            # A signal means a deadline or an eviction, so keep the log even after status 0.
            if exit_code != 0 or received_signal is not None:
                _failure_log_commands.persist_failure_logs(bundle_dir, exit_code, target)
            _failure_log_commands.record_alert_status(bundle_dir, exit_code, target)
        finally:
            shutil.rmtree(bundle_dir, ignore_errors=True)

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
