#!/usr/bin/env python3
"""Run a child command and persist failure logs plus optional SMTP alerts."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import TextIO


DEFAULT_HELPER_PATH = "/scripts/persist_k8s_failure_logs.py"
DEFAULT_ALERT_HELPER_PATH = "/scripts/send_k8s_failure_alert.py"


def _usage() -> None:
    print(
        "Usage: run_with_python_failure_logging.py -- <command> [args...]",
        file=sys.stderr,
    )


def _relay_stream(source: TextIO, mirror: TextIO, output_path: Path) -> None:
    with output_path.open("w", encoding="utf-8") as handle:
        for chunk in iter(source.readline, ""):
            mirror.write(chunk)
            mirror.flush()
            handle.write(chunk)
            handle.flush()


def _resolve_target() -> tuple[str, str, str]:
    namespace = (
        os.environ.get("POD_NAMESPACE")
        or os.environ.get("NAMESPACE")
        or os.environ.get("K8S_NAMESPACE")
        or "ihv-cenic"
    )
    resource_type = os.environ.get("RESOURCE_TYPE") or "pod"
    resource_name = os.environ.get("RESOURCE_NAME") or os.environ.get("POD_NAME") or "unknown"
    return resource_type, resource_name, namespace


def _write_bundle_metadata(bundle_dir: Path, argv: list[str], exit_code: int) -> None:
    resource_type, resource_name, namespace = _resolve_target()
    metadata_path = bundle_dir / "wrapped-command.env"
    metadata_path.write_text(
        "\n".join(
            [
                f"namespace={namespace}",
                f"resource_type={resource_type}",
                f"resource_name={resource_name}",
                f"exit_code={exit_code}",
                f"command={' '.join(argv)}",
            ]
        )
        + "\n",
        encoding="utf-8",
    )


def _persist_failure_logs(bundle_dir: Path, exit_code: int) -> None:
    if os.environ.get("PERSIST_FAILURE_LOGS", "1") == "0":
        return

    helper_path = Path(os.environ.get("PERSIST_PYTHON_K8S_LOGS_HELPER", DEFAULT_HELPER_PATH))
    if not helper_path.exists():
        print(f"WARNING: failure-log helper not found: {helper_path}", file=sys.stderr)
        return

    resource_type, resource_name, namespace = _resolve_target()
    persist_log_tail = os.environ.get("PERSIST_LOG_TAIL", "2000")
    subprocess.run(
        [
            sys.executable,
            str(helper_path),
            resource_type,
            resource_name,
            namespace,
            "--reason",
            f"wrapped command failed with exit code {exit_code}",
            "--tail",
            persist_log_tail,
            "--include-dir",
            str(bundle_dir),
        ],
        check=False,
    )


def _send_failure_alert(bundle_dir: Path, exit_code: int) -> None:
    """Invoke the shared SMTP alert helper for one failed wrapped command."""

    if os.environ.get("SEND_FAILURE_ALERTS", "1") == "0":
        return

    helper_path = Path(os.environ.get("FAILURE_ALERT_HELPER", DEFAULT_ALERT_HELPER_PATH))
    if not helper_path.exists():
        print(f"WARNING: failure-alert helper not found: {helper_path}", file=sys.stderr)
        return

    resource_type, resource_name, namespace = _resolve_target()
    subprocess.run(
        [
            sys.executable,
            str(helper_path),
            resource_type,
            resource_name,
            namespace,
            "--reason",
            f"wrapped command failed with exit code {exit_code}",
            "--exit-code",
            str(exit_code),
            "--details-file",
            str(bundle_dir / "stderr.log"),
        ],
        check=False,
    )


def main(argv: list[str] | None = None) -> int:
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
        _write_bundle_metadata(bundle_dir, command, exit_code)
        if exit_code != 0:
            _persist_failure_logs(bundle_dir, exit_code)
            _send_failure_alert(bundle_dir, exit_code)
    finally:
        shutil.rmtree(bundle_dir, ignore_errors=True)

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
