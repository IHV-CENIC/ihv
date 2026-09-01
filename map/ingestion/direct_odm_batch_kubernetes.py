"""Own Kubernetes Job transport and durable identity for direct-ODM execution.

The direct-ODM runner and publication lifecycle share this adapter so state decisions stay
independent from optional Kubernetes client imports, ApiException response handling, and
manifest metadata projection into durable execution fields.
"""

from __future__ import annotations

from collections.abc import Mapping, MutableMapping
from dataclasses import dataclass
from typing import Any, Literal

from map.ingestion.direct_odm_batch_job_support import (
    DIRECT_ODM_JOB_NAMESPACE as _DIRECT_ODM_JOB_NAMESPACE,
)


DirectOdmJobStage = Literal[
    "direct_odm_download",
    "direct_odm",
    "workspace_upload",
    "cog",
]


@dataclass(frozen=True)
class DirectOdmJobIdentity:
    """Name and namespace persisted for one submitted or adopted direct-ODM Job.

    Attributes:
        name: Rendered Kubernetes Job name.
        namespace: Namespace containing the Job.
    """

    name: str
    namespace: str


def _create_job(batch_api: Any, body: Mapping[str, Any]) -> None:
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


def record_job_identity(
    execution: MutableMapping[str, Any],
    body: Mapping[str, Any],
    *,
    stage: DirectOdmJobStage,
) -> DirectOdmJobIdentity:
    """Persist a rendered Job's identity under its typed direct-ODM stage.

    This also adopts deterministic retry Jobs that are already running or succeeded, without
    resubmitting them.

    Args:
        execution: Mutable durable execution section from one approval-manifest entry.
        body: Rendered Job manifest with explicit name and namespace metadata.
        stage: Durable execution-field prefix for the Job's direct-ODM stage.

    Returns:
        Exact Job name and namespace written to ``execution``.

    Raises:
        KeyError: If the rendered Job omits its name or namespace metadata.
    """

    metadata = dict(body["metadata"])
    identity = DirectOdmJobIdentity(
        name=str(metadata["name"]),
        namespace=str(metadata["namespace"]),
    )
    execution[f"{stage}_job_name"] = identity.name
    execution[f"{stage}_job_namespace"] = identity.namespace
    return identity


def submit_job(
    batch_api: Any,
    body: Mapping[str, Any],
    execution: MutableMapping[str, Any],
    *,
    stage: DirectOdmJobStage,
) -> DirectOdmJobIdentity:
    """Create one direct-ODM Job and persist its durable stage identity.

    Args:
        batch_api: Kubernetes BatchV1 API-compatible client.
        body: Rendered Job manifest with explicit name and namespace metadata.
        execution: Mutable durable execution section from one approval-manifest entry.
        stage: Durable execution-field prefix for the submitted Job.

    Returns:
        Exact submitted Job name and namespace written to ``execution``.

    Raises:
        Exception: Any Kubernetes API error other than an already-existing Job conflict.
        KeyError: If the rendered Job omits its name or namespace metadata.
    """

    _create_job(batch_api, body)
    return record_job_identity(execution, body, stage=stage)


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


__all__ = [
    "DirectOdmJobIdentity",
    "DirectOdmJobStage",
    "batch_api",
    "delete_job",
    "job_namespace",
    "job_state",
    "record_job_identity",
    "submit_job",
]
