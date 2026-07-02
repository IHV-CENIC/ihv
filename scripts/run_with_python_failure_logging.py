#!/usr/bin/env python3
"""Run a child command with Python-native failure logging.

The wrapper is used by lightweight Python images that do not carry ``kubectl`` or the AWS CLI.
It mirrors child stdout/stderr into a temporary bundle, delegates Kubernetes API capture to
``persist_k8s_failure_logs.py`` after nonzero exits, and invokes the shared SMTP alert helper
when alert configuration is available.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO


DEFAULT_HELPER_PATH = "/scripts/persist_k8s_failure_logs.py"
DEFAULT_ALERT_HELPER_PATH = "/scripts/send_k8s_failure_alert.py"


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


def _wrapped_command_reason(exit_code: int) -> str:
    """Return the standard reason string shared by failure-log helpers."""

    return f"wrapped command failed with exit code {exit_code}"


@dataclass(frozen=True)
class FailureLogTarget:
    """Resolved Kubernetes target for one wrapped command failure.

    Attributes:
        resource_type: Kubernetes resource kind to capture.
        resource_name: Resource name or pod name to capture.
        namespace: Kubernetes namespace that owns the resource.
    """

    resource_type: str
    resource_name: str
    namespace: str

    @classmethod
    def from_environment(cls) -> "FailureLogTarget":
        """Resolve the capture target from wrapper environment variables.

        Returns:
            Target using explicit ``RESOURCE_*`` overrides first, then pod identity and the
            repo namespace default.
        """

        namespace = (
            os.environ.get("POD_NAMESPACE")
            or os.environ.get("NAMESPACE")
            or os.environ.get("K8S_NAMESPACE")
            or "ihv-cenic"
        )
        return cls(
            resource_type=os.environ.get("RESOURCE_TYPE") or "pod",
            resource_name=os.environ.get("RESOURCE_NAME")
            or os.environ.get("POD_NAME")
            or "unknown",
            namespace=namespace,
        )


def _write_bundle_metadata(
    bundle_dir: Path,
    argv: list[str],
    exit_code: int,
    target: FailureLogTarget,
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


def _persist_failure_logs(
    bundle_dir: Path,
    exit_code: int,
    target: FailureLogTarget,
) -> None:
    """Invoke the Python-native Kubernetes capture helper after a failure.

    Args:
        bundle_dir: Temporary bundle directory containing command stdout/stderr.
        exit_code: Child command exit status.
        target: Resolved Kubernetes capture target.
    """

    if os.environ.get("PERSIST_FAILURE_LOGS", "1") == "0":
        return

    helper_path = Path(os.environ.get("PERSIST_PYTHON_K8S_LOGS_HELPER", DEFAULT_HELPER_PATH))
    if not helper_path.exists():
        print(f"WARNING: failure-log helper not found: {helper_path}", file=sys.stderr)
        return

    persist_log_tail = os.environ.get("PERSIST_LOG_TAIL", "2000")
    subprocess.run(
        [
            sys.executable,
            str(helper_path),
            target.resource_type,
            target.resource_name,
            target.namespace,
            "--reason",
            _wrapped_command_reason(exit_code),
            "--tail",
            persist_log_tail,
            "--include-dir",
            str(bundle_dir),
        ],
        check=False,
    )


def _record_alert_status(
    bundle_dir: Path,
    exit_code: int,
    target: FailureLogTarget,
) -> None:
    """Invoke the shared SMTP alert helper for one wrapped command status.

    Args:
        bundle_dir: Temporary bundle directory containing ``stderr.log``.
        exit_code: Child command exit status. Zero records an OK transition.
        target: Resolved Kubernetes capture target.
    """

    if os.environ.get("SEND_FAILURE_ALERTS", "1") == "0":
        return

    helper_path = Path(os.environ.get("FAILURE_ALERT_HELPER", DEFAULT_ALERT_HELPER_PATH))
    if not helper_path.exists():
        if exit_code != 0:
            print(f"WARNING: failure-alert helper not found: {helper_path}", file=sys.stderr)
        return

    status = "ok" if exit_code == 0 else "failing"
    reason = (
        "wrapped command succeeded"
        if exit_code == 0
        else _wrapped_command_reason(exit_code)
    )
    command = [
        sys.executable,
        str(helper_path),
        target.resource_type,
        target.resource_name,
        target.namespace,
        "--reason",
        reason,
        "--status",
        status,
        "--exit-code",
        str(exit_code),
    ]
    if exit_code != 0:
        command.extend(["--details-file", str(bundle_dir / "stderr.log")])
    subprocess.run(command, check=False)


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

    try:
        target = FailureLogTarget.from_environment()
        _write_bundle_metadata(bundle_dir, command, exit_code, target)
        if exit_code != 0:
            _persist_failure_logs(bundle_dir, exit_code, target)
        _record_alert_status(bundle_dir, exit_code, target)
    finally:
        shutil.rmtree(bundle_dir, ignore_errors=True)

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
