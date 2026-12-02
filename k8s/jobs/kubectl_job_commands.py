"""Run kubectl Job reads and creates for local operator workflows.

Job-oriented CLIs share this transport boundary so namespace placement, resource selection,
JSON output, and stdin manifest serialization cannot drift. Callers retain their own response
decoding and command-failure policy.
"""

from __future__ import annotations

from collections.abc import Mapping
import json
import subprocess
from typing import Any

from common.io.subprocess_helpers import run_text_command


def run_kubectl_job_get(
    namespace: str,
    name: str,
    *,
    check: bool = False,
) -> subprocess.CompletedProcess[str]:
    """Read one Kubernetes Job as captured JSON.

    Args:
        namespace: Namespace containing the Job.
        name: Job name to read.
        check: Whether a nonzero kubectl exit should raise ``CalledProcessError``.

    Returns:
        Completed kubectl process with captured text output.
    """

    return run_text_command(
        ["kubectl", "-n", namespace, "get", "job", name, "-o", "json"],
        check=check,
    )


def run_kubectl_job_list(
    namespace: str,
    *,
    selector: str,
    check: bool = False,
) -> subprocess.CompletedProcess[str]:
    """Read the Kubernetes Jobs that match one label selector as captured JSON.

    Args:
        namespace: Namespace containing the Jobs.
        selector: Kubernetes label selector, for example ``app=name``.
        check: Whether a nonzero kubectl exit should raise ``CalledProcessError``.

    Returns:
        Completed kubectl process with captured text output.
    """

    return run_text_command(
        ["kubectl", "-n", namespace, "get", "jobs", "-l", selector, "-o", "json"],
        check=check,
    )


def run_kubectl_job_create(
    namespace: str,
    body: Mapping[str, Any],
    *,
    check: bool = False,
) -> subprocess.CompletedProcess[str]:
    """Create one Kubernetes Job from a JSON manifest supplied on standard input.

    Args:
        namespace: Namespace where the Job should be created.
        body: Kubernetes Job manifest to serialize.
        check: Whether a nonzero kubectl exit should raise ``CalledProcessError``.

    Returns:
        Completed kubectl process with captured text output.
    """

    return run_text_command(
        ["kubectl", "-n", namespace, "create", "-f", "-"],
        check=check,
        input_text=json.dumps(body),
    )


__all__ = ["run_kubectl_job_create", "run_kubectl_job_get", "run_kubectl_job_list"]
