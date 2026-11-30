"""Run package-mode failure-log commands for minimal Python job images.

This module owns target resolution and the command environment shared by the Python failure-log
wrapper. Keeping that orchestration separate lets the wrapper concentrate on the child process,
live stream mirroring, and temporary bundle lifecycle.
"""

from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


DEFAULT_HELPER_MODULE = "k8s.failure_logging.persist_k8s_failure_logs"
DEFAULT_ALERT_MODULE = "k8s.failure_logging.send_k8s_failure_alert"


def _failure_log_module_environment() -> dict[str, str]:
    """Import helpers from this package directory or ZIP without changing the child."""

    environment = dict(os.environ)
    package_root = str(Path(__file__).resolve().parents[2])
    environment["PYTHONSAFEPATH"] = "1"
    environment["PYTHONPATH"] = (
        f"{package_root}:{environment['PYTHONPATH']}"
        if environment.get("PYTHONPATH")
        else package_root
    )
    return environment


def _wrapped_command_reason(exit_code: int) -> str:
    """Return the standard reason string shared by failure-log commands.

    Args:
        exit_code: Nonzero status returned by the wrapped command.

    Returns:
        Human-readable failure reason passed to capture and alert helpers.
    """

    return f"wrapped command failed with exit code {exit_code}"


def _run_module(arguments: list[str]) -> None:
    """Run a failure-log helper with the package ahead of the application directory.

    Args:
        arguments: Module name followed by its command-line arguments.
    """

    timeout = os.environ.get("PERSIST_HELPER_TIMEOUT_SECONDS")
    duration: float | None = None
    if timeout:
        duration = float(timeout)
        if not 0 < duration < float("inf"):
            raise ValueError("PERSIST_HELPER_TIMEOUT_SECONDS must be positive.")
    try:
        subprocess.run(
            [sys.executable, "-m", *arguments],
            check=False,
            env=_failure_log_module_environment(),
            timeout=duration,
        )
    except subprocess.TimeoutExpired:
        print("Failure-log helper reaches its deadline.", file=sys.stderr)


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
            repository namespace default.
        """

        namespace = (
            os.environ.get("POD_NAMESPACE") or os.environ.get("K8S_NAMESPACE") or "ihv-cenic"
        )
        return cls(
            resource_type=os.environ.get("RESOURCE_TYPE") or "pod",
            resource_name=os.environ.get("RESOURCE_NAME")
            or os.environ.get("POD_NAME")
            or "unknown",
            namespace=namespace,
        )


def _alert_target(capture_target: FailureLogTarget) -> FailureLogTarget:
    """Resolve an optional stable alert identity separately from capture ownership.

    Args:
        capture_target: Concrete Kubernetes resource used for diagnostic capture.

    Returns:
        Stable alert target when ``ALERT_RESOURCE_*`` overrides are present, otherwise the
        concrete capture target.
    """

    return FailureLogTarget(
        resource_type=os.environ.get("ALERT_RESOURCE_TYPE") or capture_target.resource_type,
        resource_name=os.environ.get("ALERT_RESOURCE_NAME") or capture_target.resource_name,
        namespace=os.environ.get("ALERT_RESOURCE_NAMESPACE") or capture_target.namespace,
    )


def persist_failure_logs(
    bundle_dir: Path,
    exit_code: int,
    target: FailureLogTarget,
) -> None:
    """Run the Python-native Kubernetes capture helper after a failed command.

    Set ``PERSIST_COMMAND_LOGS_ONLY=1`` to upload the included command artifacts
    without Kubernetes API capture. Other callers retain full resource triage.

    Args:
        bundle_dir: Temporary bundle directory containing command stdout and stderr.
        exit_code: Child command exit status.
        target: Resolved Kubernetes resource to capture.
    """

    if os.environ.get("PERSIST_FAILURE_LOGS", "1") == "0":
        return

    arguments = [
        DEFAULT_HELPER_MODULE,
        target.resource_type,
        target.resource_name,
        target.namespace,
        "--reason",
        _wrapped_command_reason(exit_code),
        "--tail",
        os.environ.get("PERSIST_LOG_TAIL", "2000"),
        "--include-dir",
        str(bundle_dir),
    ]
    if os.environ.get("PERSIST_COMMAND_LOGS_ONLY", "0") == "1":
        arguments.append("--command-logs-only")
    _run_module(arguments)


def record_alert_status(
    bundle_dir: Path,
    exit_code: int,
    target: FailureLogTarget,
) -> None:
    """Run the SMTP alert helper for one wrapped command status transition.

    Args:
        bundle_dir: Temporary bundle directory containing ``stderr.log``.
        exit_code: Child command exit status. Zero records an OK transition.
        target: Concrete Kubernetes capture target; optional ``ALERT_RESOURCE_*`` values
            replace only the identity passed to the alert helper.
    """

    if os.environ.get("SEND_FAILURE_ALERTS", "1") == "0":
        return

    target = _alert_target(target)
    arguments = [
        DEFAULT_ALERT_MODULE,
        target.resource_type,
        target.resource_name,
        target.namespace,
        "--reason",
        "wrapped command succeeded" if exit_code == 0 else _wrapped_command_reason(exit_code),
        "--status",
        "ok" if exit_code == 0 else "failing",
        "--exit-code",
        str(exit_code),
    ]
    if exit_code != 0:
        arguments.extend(["--details-file", str(bundle_dir / "stderr.log")])
    _run_module(arguments)
