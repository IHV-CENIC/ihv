"""Traverse Kubernetes workloads for Python-native failure-log bundles.

The Python-native persistence command supplies a bundle directory and target identity. This
module owns resource-specific traversal. In-cluster API transport belongs to
:mod:`k8s.runtime.k8s_service_account`, canonical JSON persistence belongs to
:mod:`common.io.json_helpers`, and per-Pod log materialization belongs to
:mod:`k8s.failure_logging.k8s_failure_bundle_artifacts`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from k8s.failure_logging.k8s_failure_bundle_artifacts import (
    capture_pod_logs as _capture_pod_logs,
)
from k8s.runtime.k8s_service_account import (
    KubernetesServiceAccountClient as _KubernetesServiceAccountClient,
)
from common.io.json_helpers import write_json as _write_json


@dataclass(frozen=True)
class _WorkloadCaptureSpec:
    """Describe one supported non-Pod Kubernetes failure-bundle traversal.

    Attributes:
        api_version: Kubernetes API group and version used for the primary resource.
        related_path: Optional controller-dependent collection requested by label selector.
        related_output: Bundle filename paired with ``related_path``.
    """

    api_version: Literal["apps/v1", "batch/v1"]
    related_path: str | None = None
    related_output: str | None = None


_WORKLOAD_CAPTURE_SPECS: dict[
    Literal["deployment", "job", "statefulset"], _WorkloadCaptureSpec
] = {
    "deployment": _WorkloadCaptureSpec(
        api_version="apps/v1",
        related_path="replicasets",
        related_output="replicasets.json",
    ),
    "job": _WorkloadCaptureSpec(api_version="batch/v1"),
    "statefulset": _WorkloadCaptureSpec(
        api_version="apps/v1",
        related_path="controllerrevisions",
        related_output="controllerrevisions.json",
    ),
}


def _selector_from_match_labels(payload: dict[str, Any]) -> str:
    """Build a Kubernetes label selector from a workload ``matchLabels`` block.

    Args:
        payload: Deployment or StatefulSet API response.

    Returns:
        Comma-separated equality selector, or an empty string when labels are absent.
    """

    labels = payload.get("spec", {}).get("selector", {}).get("matchLabels", {})
    return ",".join(f"{key}={value}" for key, value in labels.items())


def _pod_names_from_list(payload: dict[str, Any]) -> list[str]:
    """Return named pods from a Kubernetes list response in API order.

    Args:
        payload: Kubernetes PodList-shaped response.

    Returns:
        Non-empty pod names in their response order.
    """

    return [
        item.get("metadata", {}).get("name", "")
        for item in payload.get("items", [])
        if item.get("metadata", {}).get("name")
    ]


def capture_workload_bundle(
    client: _KubernetesServiceAccountClient,
    bundle_dir: Path,
    namespace: str,
    *,
    resource_type: Literal["deployment", "job", "statefulset"],
    resource_name: str,
    tail_lines: int,
) -> None:
    """Capture one Job or controller plus its selected dependents and Pod logs.

    Controllers without ``matchLabels`` retain only their primary JSON artifact because
    related resources cannot be selected safely.

    Args:
        client: Authenticated read-only Kubernetes API client.
        bundle_dir: Local directory receiving JSON and log artifacts.
        namespace: Namespace containing the workload.
        resource_type: Supported Job, Deployment, or StatefulSet kind.
        resource_name: Workload name used for the API read and Pod selector.
        tail_lines: Maximum current or previous log lines requested per container.

    Raises:
        ValueError: If ``resource_type`` is not a supported workload kind.
    """

    try:
        spec = _WORKLOAD_CAPTURE_SPECS[resource_type]
    except KeyError as error:
        raise ValueError(f"unsupported workload resource type: {resource_type}") from error

    payload = client.request(
        f"/apis/{spec.api_version}/namespaces/{namespace}/{resource_type}s/{resource_name}"
    )
    _write_json(
        bundle_dir / f"{resource_type}.json",
        payload,
        create_parents=True,
        sort_keys=True,
    )
    selector = (
        f"job-name={resource_name}"
        if resource_type == "job"
        else _selector_from_match_labels(payload)
    )
    if not selector:
        return
    if spec.related_path is not None and spec.related_output is not None:
        related_payload = client.request(
            f"/apis/apps/v1/namespaces/{namespace}/{spec.related_path}",
            query={"labelSelector": selector},
        )
        _write_json(
            bundle_dir / spec.related_output,
            related_payload,
            create_parents=True,
            sort_keys=True,
        )
    _capture_selected_pods(client, bundle_dir, namespace, selector, tail_lines)


def capture_pod_bundle(
    client: _KubernetesServiceAccountClient,
    bundle_dir: Path,
    namespace: str,
    resource_name: str,
    tail_lines: int,
) -> None:
    """Capture API JSON and current/previous container logs for one pod.

    Args:
        client: Authenticated read-only Kubernetes API client.
        bundle_dir: Local directory receiving JSON and log artifacts.
        namespace: Namespace containing the pod.
        resource_name: Pod name to capture.
        tail_lines: Maximum current or previous log lines requested per container.
    """

    pod_payload = client.request(f"/api/v1/namespaces/{namespace}/pods/{resource_name}")
    _capture_pod_logs(client, bundle_dir, namespace, pod_payload, tail_lines)


def _capture_selected_pods(
    client: _KubernetesServiceAccountClient,
    bundle_dir: Path,
    namespace: str,
    selector: str,
    tail_lines: int,
) -> None:
    """Capture the selected Pod list and materialize every selected Pod's logs.

    Args:
        client: Authenticated read-only Kubernetes API client.
        bundle_dir: Local directory receiving JSON and log artifacts.
        namespace: Namespace containing the Pods.
        selector: Exact label selector already scoped to one workload.
        tail_lines: Maximum current or previous log lines requested per container.
    """

    pods_payload = client.request(
        f"/api/v1/namespaces/{namespace}/pods",
        query={"labelSelector": selector},
    )
    _write_json(
        bundle_dir / "pods.json",
        pods_payload,
        create_parents=True,
        sort_keys=True,
    )
    for pod_name in _pod_names_from_list(pods_payload):
        pod_payload = client.request(f"/api/v1/namespaces/{namespace}/pods/{pod_name}")
        _capture_pod_logs(client, bundle_dir, namespace, pod_payload, tail_lines)


__all__ = [
    "capture_pod_bundle",
    "capture_workload_bundle",
]
