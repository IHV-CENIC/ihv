#!/usr/bin/env python3
"""Run a child command with Python-native failure logging.

The wrapper is used by lightweight Python images that do not carry ``kubectl`` or the AWS CLI.
It owns child-process stream mirroring and temporary bundle cleanup, while
``failure_log_python_commands`` owns target resolution and package-mode helper invocation.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import TextIO

from scripts import failure_log_python_commands as _failure_log_commands


def _usage() -> None:
    """Print the command-line usage error to stderr."""

    print(
        "Usage: run_with_python_failure_logging.py -- <command> [args...]",
        file=sys.stderr,
    )


def _relay_stream(source: TextIO, mirror: TextIO, output_path: Path) -> None:
    """Mirror a child process stream to the console and bundle log file.

    Args:
        source: Text stream from the child process.
        mirror: Parent stdout or stderr stream to preserve live logs.
        output_path: Bundle log path that receives the same stream content.
    """

    with output_path.open("w", encoding="utf-8") as handle:
        for chunk in iter(source.readline, ""):
            mirror.write(chunk)
            mirror.flush()
            handle.write(chunk)
            handle.flush()


def _write_bundle_metadata(
    bundle_dir: Path,
    argv: list[str],
    exit_code: int,
    target: _failure_log_commands.FailureLogTarget,
) -> None:
    """Write metadata describing the wrapped command into the temporary bundle.

    Args:
        bundle_dir: Temporary bundle directory.
        argv: Child command arguments.
        exit_code: Child command exit status.
        target: Resolved Kubernetes capture target.
    """

    metadata_path = bundle_dir / "wrapped-command.env"
    metadata_path.write_text(
        "\n".join(
            [
                f"namespace={target.namespace}",
                f"resource_type={target.resource_type}",
                f"resource_name={target.resource_name}",
                f"exit_code={exit_code}",
                f"command={' '.join(argv)}",
            ]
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
        args=(process.stdout, sys.stdout, stdout_log),
        daemon=True,
    )
    stderr_thread = threading.Thread(
        target=_relay_stream,
        args=(process.stderr, sys.stderr, stderr_log),
        daemon=True,
    )
    stdout_thread.start()
    stderr_thread.start()

    exit_code = process.wait()
    stdout_thread.join()
    stderr_thread.join()
    process.stdout.close()
    process.stderr.close()

    try:
        target = _failure_log_commands.FailureLogTarget.from_environment()
        _write_bundle_metadata(bundle_dir, command, exit_code, target)
        if exit_code != 0:
            _failure_log_commands.persist_failure_logs(bundle_dir, exit_code, target)
        _failure_log_commands.record_alert_status(bundle_dir, exit_code, target)
    finally:
        shutil.rmtree(bundle_dir, ignore_errors=True)

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
