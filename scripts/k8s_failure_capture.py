"""Traverse Kubernetes workloads for Python-native failure-log bundles.

The Python-native persistence command supplies a bundle directory and target identity. This
module owns resource-specific traversal. In-cluster API transport belongs to
:mod:`scripts.k8s_failure_capture_client`, canonical JSON persistence belongs to
:mod:`scripts.json_helpers`, and per-Pod log materialization belongs to
:mod:`scripts.k8s_failure_bundle_artifacts`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from scripts.k8s_failure_bundle_artifacts import (
    capture_pod_logs as _capture_pod_logs,
)
from scripts.k8s_failure_capture_client import KubernetesClient as _KubernetesClient
from scripts.json_helpers import write_json as _write_json


def selector_from_match_labels(payload: dict[str, Any]) -> str:
    """Build a Kubernetes label selector from a workload ``matchLabels`` block.

    Args:
        payload: Deployment or StatefulSet API response.

    Returns:
        Comma-separated equality selector, or an empty string when labels are absent.
    """

    labels = payload.get("spec", {}).get("selector", {}).get("matchLabels", {})
    return ",".join(f"{key}={value}" for key, value in labels.items())


def pod_names_from_list(payload: dict[str, Any]) -> list[str]:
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


def capture_job_bundle(
    client: _KubernetesClient,
    bundle_dir: Path,
    namespace: str,
    resource_name: str,
    tail_lines: int,
) -> None:
    """Capture Job JSON, the matching pod list, and logs for every Job pod.

    Args:
        client: Authenticated read-only Kubernetes API client.
        bundle_dir: Local directory receiving JSON and log artifacts.
        namespace: Namespace containing the Job.
        resource_name: Job name used for the API read and ``job-name`` selector.
        tail_lines: Maximum current or previous log lines requested per container.
    """

    job_payload = client.request(f"/apis/batch/v1/namespaces/{namespace}/jobs/{resource_name}")
    _write_json(bundle_dir / "job.json", job_payload, create_parents=True, sort_keys=True)
    pods_payload = client.request(
        f"/api/v1/namespaces/{namespace}/pods",
        query={"labelSelector": f"job-name={resource_name}"},
    )
    _write_json(bundle_dir / "pods.json", pods_payload, create_parents=True, sort_keys=True)
    for pod_name in pod_names_from_list(pods_payload):
        pod_payload = client.request(f"/api/v1/namespaces/{namespace}/pods/{pod_name}")
        _capture_pod_logs(client, bundle_dir, namespace, pod_payload, tail_lines)


def capture_pod_bundle(
    client: _KubernetesClient,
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


def capture_controller_bundle(
    client: _KubernetesClient,
    bundle_dir: Path,
    namespace: str,
    resource_type: str,
    resource_name: str,
    related_path: str,
    related_output: str,
    tail_lines: int,
) -> None:
    """Capture a Deployment or StatefulSet bundle with matching pods and dependents.

    When the controller has no ``matchLabels`` selector, only its primary JSON artifact is
    written because related resources cannot be selected safely.

    Args:
        client: Authenticated read-only Kubernetes API client.
        bundle_dir: Local directory receiving JSON and log artifacts.
        namespace: Namespace containing the controller.
        resource_type: Singular ``deployment`` or ``statefulset`` API resource name.
        resource_name: Controller name to capture.
        related_path: Plural dependent-resource path, such as ``replicasets``.
        related_output: Bundle filename for the dependent-resource list.
        tail_lines: Maximum current or previous log lines requested per container.
    """

    payload = client.request(
        f"/apis/apps/v1/namespaces/{namespace}/{resource_type}s/{resource_name}"
    )
    _write_json(
        bundle_dir / f"{resource_type}.json",
        payload,
        create_parents=True,
        sort_keys=True,
    )
    selector = selector_from_match_labels(payload)
    if selector:
        related_payload = client.request(
            f"/apis/apps/v1/namespaces/{namespace}/{related_path}",
            query={"labelSelector": selector},
        )
        _write_json(
            bundle_dir / related_output,
            related_payload,
            create_parents=True,
            sort_keys=True,
        )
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
        for pod_name in pod_names_from_list(pods_payload):
            pod_payload = client.request(f"/api/v1/namespaces/{namespace}/pods/{pod_name}")
            _capture_pod_logs(client, bundle_dir, namespace, pod_payload, tail_lines)


__all__ = [
    "capture_controller_bundle",
    "capture_job_bundle",
    "capture_pod_bundle",
    "pod_names_from_list",
    "selector_from_match_labels",
]
