"""Build generic Kubernetes Job and Pod fragments for map-ingestion stages.

Stage-specific modules provide their container commands, volumes, scheduling choices, and
resource values. This owner assembles those inputs into the shared ``batch/v1`` envelope.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any


def build_kubernetes_job_manifest(
    *,
    name: str,
    namespace: str,
    labels: Mapping[str, str],
    active_deadline_seconds: int,
    containers: Sequence[Mapping[str, Any]],
    volumes: Sequence[Mapping[str, Any]],
    init_containers: Sequence[Mapping[str, Any]] = (),
    node_selector: Mapping[str, str] | None = None,
    tolerations: Sequence[Mapping[str, str]] | None = None,
    include_linux_node_selector: bool = True,
    scheduling_wait_seconds: int | None = None,
) -> dict[str, Any]:
    """Build one Kubernetes Job while retaining caller-owned Pod-stage content.

    Args:
        name: Bounded Kubernetes Job name.
        namespace: Kubernetes namespace that owns the Job.
        labels: Stable labels copied to Job and Pod metadata.
        active_deadline_seconds: Maximum run time. Without ``scheduling_wait_seconds`` it
            bounds the Job from its creation, so time in the scheduling queue counts.
        containers: Main container definitions in execution order.
        volumes: Pod volume definitions consumed by the stage containers.
        init_containers: Optional init-container definitions in execution order.
        node_selector: Explicit Pod node selector. When omitted, Linux is selected unless
            ``include_linux_node_selector`` is false.
        tolerations: Optional Pod tolerations, such as the GPU scheduling toleration.
        include_linux_node_selector: Whether a Pod without an explicit selector targets Linux.
        scheduling_wait_seconds: Optional queue allowance. When given, the Pod deadline holds
            the run time and counts from the Pod's start on a node, after scheduling, so it
            covers the image pull, init containers and the run. The Job deadline becomes the
            wait plus the run, as an outer cap. A run timeout then fails the Pod with reason
            ``DeadlineExceeded``. A Job that waits too long fails with that reason on the Job.

    Returns:
        A directly applicable ``batch/v1`` Kubernetes Job manifest.
    """

    pod_spec: dict[str, Any] = {"restartPolicy": "Never"}
    job_deadline = active_deadline_seconds
    if scheduling_wait_seconds is not None:
        if type(scheduling_wait_seconds) is not int or scheduling_wait_seconds < 0:
            raise ValueError("scheduling_wait_seconds must be a nonnegative integer")
        pod_spec["activeDeadlineSeconds"] = active_deadline_seconds
        job_deadline = active_deadline_seconds + scheduling_wait_seconds
    if node_selector is not None:
        pod_spec["nodeSelector"] = dict(node_selector)
    elif include_linux_node_selector:
        pod_spec["nodeSelector"] = {"kubernetes.io/os": "linux"}
    if init_containers:
        pod_spec["initContainers"] = list(init_containers)
    if tolerations:
        pod_spec["tolerations"] = list(tolerations)
    pod_spec["containers"] = list(containers)
    pod_spec["volumes"] = list(volumes)
    return {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {"name": name, "namespace": namespace, "labels": dict(labels)},
        "spec": {
            "backoffLimit": 0,
            "activeDeadlineSeconds": job_deadline,
            "ttlSecondsAfterFinished": 604800,
            "template": {"metadata": {"labels": dict(labels)}, "spec": pod_spec},
        },
    }


def kubernetes_job_resources(
    *,
    cpu: str,
    memory: str,
    ephemeral_request: str,
    ephemeral_limit: str,
    gpu: str | None = None,
    gpu_resource: str = "nvidia.com/gpu",
) -> dict[str, dict[str, str]]:
    """Return equal CPU/memory limits and requests with optional NVIDIA GPU reservation.

    Args:
        cpu: CPU amount used for both requests and limits.
        memory: Memory amount used for both requests and limits.
        ephemeral_request: Requested ephemeral storage.
        ephemeral_limit: Maximum ephemeral storage.
        gpu: Optional NVIDIA GPU count used for both requests and limits.
        gpu_resource: NVIDIA resource name, including product names such as nvidia.com/h100.

    Returns:
        Kubernetes resource requirements for one container.
    """

    requests = {"cpu": cpu, "memory": memory, "ephemeral-storage": ephemeral_request}
    limits = {"cpu": cpu, "memory": memory, "ephemeral-storage": ephemeral_limit}
    if gpu is not None:
        requests[gpu_resource] = gpu
        limits[gpu_resource] = gpu
    return {"requests": requests, "limits": limits}


def volume_mounts(name: str, path: str) -> list[dict[str, str]]:
    """Return a one-entry named volume-mount list.

    Args:
        name: Name of a Pod volume.
        path: Absolute mount path inside the container.

    Returns:
        Kubernetes volume-mount configuration for the named volume.
    """

    return [{"name": name, "mountPath": path}]


__all__ = [
    "build_kubernetes_job_manifest",
    "kubernetes_job_resources",
    "volume_mounts",
]
