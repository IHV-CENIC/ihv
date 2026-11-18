"""Adapt captured kubectl Job commands to the minimal Batch read/create interface.

This owner decodes Job JSON and maps command failures to Kubernetes-style status codes.
``kubectl_job_commands`` retains context, namespace, resource selection, and serialization.
Both local ODM operator commands use this adapter without the Kubernetes Python package.
"""

from __future__ import annotations

import json
from typing import Any

from k8s.jobs.kubectl_job_commands import run_kubectl_job_create, run_kubectl_job_get


class KubectlApiError(RuntimeError):
    """Expose a Kubernetes-style status code to Batch callers."""

    def __init__(self, status: int, message: str) -> None:
        """Store the normalized Kubernetes status and operator-visible message.

        Args:
            status: Normalized Kubernetes-style status or command failure code.
            message: Failure detail returned by ``kubectl``.
        """

        super().__init__(message)
        self.status = status


class KubectlBatchApi:
    """Minimal BatchV1Api adapter for local operators without the Kubernetes Python package."""

    def read_namespaced_job(self, *, name: str, namespace: str) -> dict[str, Any]:
        """Read one Job JSON document through the configured ``kubectl`` context.

        Args:
            name: Kubernetes Job name to query.
            namespace: Namespace containing the Job.

        Returns:
            Decoded Kubernetes Job object.

        Raises:
            KubectlApiError: If ``kubectl get job`` exits nonzero.
            json.JSONDecodeError: If successful command output is not valid JSON.
        """

        result = run_kubectl_job_get(namespace, name)
        if result.returncode:
            raise _kubectl_error(result.stderr)
        return json.loads(result.stdout)

    def create_namespaced_job(self, *, namespace: str, body: dict[str, Any]) -> None:
        """Create one rendered Job through the configured ``kubectl`` context.

        Args:
            namespace: Namespace where the Job should be created.
            body: Rendered Kubernetes Job manifest.

        Raises:
            KubectlApiError: If ``kubectl create`` exits nonzero.
        """

        result = run_kubectl_job_create(namespace, body)
        if result.returncode:
            raise _kubectl_error(result.stderr)


def _kubectl_error(stderr: str) -> KubectlApiError:
    """Normalize a ``kubectl`` failure to the retry owner's status protocol.

    Args:
        stderr: Standard-error text returned by a failed ``kubectl`` command.

    Returns:
        Error with status 404 for NotFound, 409 for AlreadyExists, or 1 for other failures.
    """

    message = stderr.strip() or "kubectl Batch API request failed"
    lowered = message.lower()
    if "notfound" in lowered or "not found" in lowered:
        status = 404
    elif "alreadyexists" in lowered or "already exists" in lowered:
        status = 409
    else:
        status = 1
    return KubectlApiError(status, message)


__all__ = ["KubectlApiError", "KubectlBatchApi"]
