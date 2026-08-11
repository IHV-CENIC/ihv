"""Create and wait for planned I360 stitch Jobs one stage at a time."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable, Mapping
from typing import Any

from map.ingestion.i360_stitch_execution_plan import plan_i360_stitch_jobs


def run_i360_stitch_jobs(
    manifest: Mapping[str, Any],
    *,
    kubectl_binary: str = "kubectl",
    wait_timeout: str = "25h",
    command_runner: Callable[..., Any] = subprocess.run,
) -> dict[str, Any]:
    """Create and wait for every I360 stage in source-to-publish order.

    ``kubectl create`` intentionally rejects an existing Job. Re-running a completed batch
    would otherwise let Kubernetes report immediate success without a new stitch operation.

    Args:
        manifest: Rendered Kubernetes ``List`` containing complete I360 stitch datasets.
        kubectl_binary: Kubectl executable used for Job creation and waits.
        wait_timeout: Per-Job Kubernetes completion timeout.
        command_runner: Subprocess-compatible callable used to execute kubectl.

    Returns:
        Stable counts and identities for all completed Jobs.

    Raises:
        ValueError: If the execution-plan owner rejects the manifest contract.
        subprocess.CalledProcessError: If Job creation or completion waiting fails.
    """

    completed: list[dict[str, str]] = []
    for job in plan_i360_stitch_jobs(manifest):
        command_runner(
            [kubectl_binary, "create", "-f", "-"],
            input=json.dumps(job.manifest, sort_keys=True),
            text=True,
            check=True,
        )
        command_runner(
            [
                kubectl_binary,
                "-n",
                job.namespace,
                "wait",
                "--for=condition=complete",
                f"--timeout={wait_timeout}",
                f"job/{job.name}",
            ],
            text=True,
            check=True,
        )
        completed.append({"name": job.name, "namespace": job.namespace, "stage": job.stage})
    return {"job_count": len(completed), "completed_jobs": completed}


__all__ = ["run_i360_stitch_jobs"]
