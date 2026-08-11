"""Own Kubernetes Job transport for direct-ODM batch execution.

The direct-ODM runner and publication lifecycle share this adapter so state decisions stay
independent from optional Kubernetes client imports and ApiException response handling.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from map.ingestion.direct_odm_batch_job_support import (
    DIRECT_ODM_JOB_NAMESPACE as _DIRECT_ODM_JOB_NAMESPACE,
)


def create_job(batch_api: Any, body: Mapping[str, Any]) -> None:
    """Create one rendered Job, accepting an existing Kubernetes conflict.

    Args:
        batch_api: Kubernetes BatchV1 API-compatible client.
        body: Rendered Job manifest with metadata and optional namespace.

    Raises:
        Exception: Any Kubernetes API error other than an already-existing Job conflict.
    """

    metadata = dict(body.get("metadata") or {})
    namespace = str(metadata.get("namespace") or _DIRECT_ODM_JOB_NAMESPACE)
    try:
        batch_api.create_namespaced_job(namespace=namespace, body=dict(body))
    except Exception as exc:  # Kubernetes ApiException is optional outside the cluster.
        if getattr(exc, "status", None) != 409:
            raise


def delete_job(batch_api: Any, *, name: str, namespace: str) -> None:
    """Request background deletion of a deterministic Job before recreating it.

    Args:
        batch_api: Kubernetes BatchV1 API-compatible client.
        name: Existing Job name to delete.
        namespace: Namespace containing the Job.

    Raises:
        Exception: Any Kubernetes API error other than a missing Job response.
    """

    try:
        batch_api.delete_namespaced_job(
            name=name,
            namespace=namespace,
            propagation_policy="Background",
        )
    except Exception as exc:  # Kubernetes ApiException is optional outside the cluster.
        if getattr(exc, "status", None) != 404:
            raise


def job_namespace(execution: Mapping[str, Any], field: str) -> str:
    """Return a recorded Job namespace or the canonical direct-ODM namespace.

    Args:
        execution: Durable execution section from one approval-manifest entry.
        field: Namespace field to read from that execution section.

    Returns:
        The recorded namespace, or the direct-ODM namespace when it is absent.
    """

    return str(execution.get(field) or _DIRECT_ODM_JOB_NAMESPACE)


def job_state(batch_api: Any, name: str, *, namespace: str) -> str:
    """Return the normalized lifecycle state for one Kubernetes Job.

    Args:
        batch_api: Kubernetes BatchV1 API-compatible client.
        name: Job name to query.
        namespace: Namespace containing the Job.

    Returns:
        ``missing``, ``failed``, ``succeeded``, or ``running``.

    Raises:
        Exception: A Kubernetes API error other than a missing Job response.
    """

    try:
        job = batch_api.read_namespaced_job(name=name, namespace=namespace)
    except Exception as exc:  # Kubernetes ApiException is optional outside the cluster.
        if getattr(exc, "status", None) == 404:
            return "missing"
        raise
    status: Any
    if isinstance(job, Mapping):
        status = job.get("status", {})
    else:
        status = getattr(job, "status", None)
    if isinstance(status, Mapping):
        succeeded = status.get("succeeded")
        failed = status.get("failed")
    else:
        succeeded = getattr(status, "succeeded", None)
        failed = getattr(status, "failed", None)
    if failed:
        return "failed"
    if succeeded:
        return "succeeded"
    return "running"


def batch_api() -> Any:
    """Build a BatchV1 API client for in-cluster or local execution.

    Returns:
        Configured Kubernetes BatchV1 API client.

    Raises:
        kubernetes.config.ConfigException: If neither in-cluster nor local configuration loads.
    """

    from kubernetes import client, config  # type: ignore[import-not-found]

    try:
        config.load_incluster_config()
    except config.ConfigException:
        config.load_kube_config()
    return client.BatchV1Api()


__all__ = ["batch_api", "create_job", "delete_job", "job_namespace", "job_state"]
