"""Build shared Kubernetes Job fragments for map-ingestion batch renderers.

Stage-specific modules own their container commands, PVC choices, and resource profiles. This
module owns common Kubernetes and rclone envelopes. Its fragments render identically for
direct-ODM and I360 MediaSDK batch Jobs.
"""

from __future__ import annotations

import hashlib
import re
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
) -> dict[str, Any]:
    """Build one Kubernetes Job while retaining caller-owned Pod-stage content.

    Args:
        name: Bounded Kubernetes Job name.
        namespace: Kubernetes namespace that owns the Job.
        labels: Stable labels copied to Job and Pod metadata.
        active_deadline_seconds: Maximum allowed Job run time.
        containers: Main container definitions in execution order.
        volumes: Pod volume definitions consumed by the stage containers.
        init_containers: Optional init-container definitions in execution order.
        node_selector: Explicit Pod node selector. When omitted, Linux is selected unless
            ``include_linux_node_selector`` is false.
        tolerations: Optional Pod tolerations, such as the GPU scheduling toleration.
        include_linux_node_selector: Whether a Pod without an explicit selector targets Linux.

    Returns:
        A directly applicable ``batch/v1`` Kubernetes Job manifest.
    """

    pod_spec: dict[str, Any] = {"restartPolicy": "Never"}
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
            "activeDeadlineSeconds": active_deadline_seconds,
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
) -> dict[str, dict[str, str]]:
    """Return equal CPU/memory limits and requests with optional NVIDIA GPU reservation.

    Args:
        cpu: CPU amount used for both requests and limits.
        memory: Memory amount used for both requests and limits.
        ephemeral_request: Requested ephemeral storage.
        ephemeral_limit: Maximum ephemeral storage.
        gpu: Optional NVIDIA GPU count used for both requests and limits.

    Returns:
        Kubernetes resource requirements for one container.
    """

    requests = {"cpu": cpu, "memory": memory, "ephemeral-storage": ephemeral_request}
    limits = {"cpu": cpu, "memory": memory, "ephemeral-storage": ephemeral_limit}
    if gpu is not None:
        requests["nvidia.com/gpu"] = gpu
        limits["nvidia.com/gpu"] = gpu
    return {"requests": requests, "limits": limits}


def build_rclone_container(
    *,
    name: str,
    script: str,
    resources: Mapping[str, Mapping[str, str]],
    volume_mounts: Sequence[Mapping[str, str]],
    bootstrap_config: bool = True,
) -> dict[str, Any]:
    """Build one rclone transfer container with the IHV storage configuration contract.

    Stage owners provide their command, resources, and mounts. The COG upload stage may disable
    configuration bootstrap because its preceding init container has already written the shared
    rclone configuration volume.

    Args:
        name: Kubernetes container name for the pipeline stage.
        script: POSIX shell command sequence owned by the calling stage.
        resources: Kubernetes resource requirements for the transfer container.
        volume_mounts: Mounts required by the stage, including its rclone configuration volume.
        bootstrap_config: Whether to write the rclone configuration before running ``script``.

    Returns:
        Kubernetes container definition using the standard rclone image and IHV credentials.
    """

    configuration = rclone_config_script() if bootstrap_config else ""
    return {
        "name": name,
        "image": "docker.io/rclone/rclone:1",
        "command": ["/bin/sh", "-c"],
        "args": [configuration + script],
        "envFrom": [{"secretRef": {"name": "scaleodm-secrets"}}],
        "resources": dict(resources),
        "volumeMounts": list(volume_mounts),
    }


def rclone_config_script() -> str:
    """Return the in-container rclone configuration bootstrap for IHV S3 storage.

    Returns:
        POSIX shell that writes the authenticated path-style rclone configuration expected by
        transfer containers.
    """

    return (
        "set -eu\nmkdir -p /config/rclone\ncat > /config/rclone/rclone.conf <<EOF\n"
        "[s3]\ntype = s3\nprovider = Other\nenv_auth = true\n"
        "region = ${AWS_DEFAULT_REGION:-us-east-1}\nendpoint = ${AWS_S3_ENDPOINT}\n"
        "force_path_style = true\nEOF\n"
    )


def volume_mounts(name: str, path: str) -> list[dict[str, str]]:
    """Return a one-entry named volume-mount list.

    Args:
        name: Name of a Pod volume.
        path: Absolute mount path inside the container.

    Returns:
        Kubernetes volume-mount configuration for the named volume.
    """

    return [{"name": name, "mountPath": path}]


def kubernetes_stage_labels(
    application_name: str,
    batch_id: str,
    dataset_id: str,
    stage: str,
    *,
    resource_profile: str | None = None,
) -> dict[str, str]:
    """Return common identity and optional resource-profile labels for a batch Job stage.

    Args:
        application_name: Stable ``app.kubernetes.io/name`` value for one pipeline.
        batch_id: Manifest batch identifier.
        dataset_id: Source dataset identifier.
        stage: Pipeline-stage identifier.
        resource_profile: Optional scheduler-facing profile selected by the calling pipeline.

    Returns:
        Labels shared by the Job and its Pod template. The resource-profile label is omitted
        when the stage has no profile selection.
    """

    labels = {
        "app.kubernetes.io/name": application_name,
        "ihv.cenic/batch": kubernetes_slug(batch_id)[:63],
        "ihv.cenic/dataset": kubernetes_slug(dataset_id)[:63],
        "ihv.cenic/stage": stage,
    }
    if resource_profile is not None:
        labels["ihv.cenic/resource-profile"] = resource_profile
    return labels


def bounded_kubernetes_job_name(
    prefix: str,
    value: str,
    *,
    hash_value: str | None = None,
) -> str:
    """Build a bounded Job name that remains distinct after value-slug truncation.

    Args:
        prefix: Pipeline- and stage-specific Job-name prefix.
        value: Value rendered as the readable Job-name slug.
        hash_value: Optional value that determines the collision-prevention digest. This allows
            batch-scoped retries to keep a readable dataset slug.

    Returns:
        A DNS-compatible Kubernetes Job name no longer than 63 characters.
    """

    slug = kubernetes_slug(value)
    digest_source = hash_value if hash_value is not None else value
    digest = hashlib.sha1(digest_source.encode("utf-8")).hexdigest()[:8]
    return f"{prefix}-{slug[: 53 - len(prefix)]}-{digest}".rstrip("-")


def kubernetes_slug(value: str) -> str:
    """Normalize a value for Kubernetes Job names and label values.

    Args:
        value: Source identifier to normalize.

    Returns:
        Lowercase ASCII text with non-alphanumeric runs replaced by one hyphen.
    """

    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


__all__ = [
    "bounded_kubernetes_job_name",
    "build_kubernetes_job_manifest",
    "build_rclone_container",
    "kubernetes_job_resources",
    "kubernetes_slug",
    "kubernetes_stage_labels",
    "rclone_config_script",
    "volume_mounts",
]
