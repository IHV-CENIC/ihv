#!/usr/bin/env python3
"""Run a child command with Python-native failure logging.

The wrapper is used by lightweight Python images that do not carry ``kubectl`` or the AWS CLI.
It owns child-process stream mirroring and temporary bundle cleanup, while
``failure_log_python_commands`` owns target resolution and package-mode helper invocation.
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import TextIO

from k8s.failure_logging import failure_log_python_commands as _failure_log_commands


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
    """Mirror live output and retain an optional bounded, redacted UTF-8 tail.

    Args:
        source: Child stdout or stderr.
        mirror: Original live output destination.
        output_path: Diagnostic artifact path.
        max_bytes: Tail byte limit. Zero retains the original unlimited capture.
        secrets: Environment values to remove from the retained tail.
    """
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
) -> None:
    """Write metadata describing the wrapped command into the temporary bundle.

    Args:
        bundle_dir: Temporary bundle directory.
        argv: Child command arguments.
        exit_code: Child command exit status.
        target: Resolved Kubernetes capture target.
        max_bytes: Optional byte limit for each retained stream.
        secrets: Environment values removed from command metadata.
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

    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )
    assert process.stdout is not None
    assert process.stderr is not None

    stdout_thread = threading.Thread(
        target=_relay_stream,
        args=(process.stdout, sys.stdout, stdout_log, max_bytes, secrets),
        daemon=True,
    )
    stderr_thread = threading.Thread(
        target=_relay_stream,
        args=(process.stderr, sys.stderr, stderr_log, max_bytes, secrets),
        daemon=True,
    )

    def forward_termination(signum: int, _frame: object) -> None:
        """Send the container's termination request to the original application."""
        process.send_signal(signum)

    previous_handler = None
    if threading.current_thread() is threading.main_thread():
        previous_handler = signal.signal(signal.SIGTERM, forward_termination)
    stdout_thread.start()
    stderr_thread.start()

    try:
        exit_code = process.wait()
    finally:
        if previous_handler is not None:
            signal.signal(signal.SIGTERM, previous_handler)
    # Popen uses negative signals. Container exit status uses 128 plus the signal.
    if exit_code < 0:
        exit_code = 128 - exit_code
    stdout_thread.join()
    stderr_thread.join()
    process.stdout.close()
    process.stderr.close()

    try:
        target = _failure_log_commands.FailureLogTarget.from_environment()
        _write_bundle_metadata(bundle_dir, command, exit_code, target, max_bytes, secrets)
        if exit_code != 0:
            _failure_log_commands.persist_failure_logs(bundle_dir, exit_code, target)
        _failure_log_commands.record_alert_status(bundle_dir, exit_code, target)
    finally:
        shutil.rmtree(bundle_dir, ignore_errors=True)

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
