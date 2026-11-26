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
from tempfile import TemporaryDirectory
from typing import Any, Literal

from k8s.failure_logging.k8s_failure_bundle_artifacts import (
    capture_pod_logs as _capture_pod_logs,
)
from k8s.runtime.k8s_service_account import (
    KubernetesApiError,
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


def _job_pod_selector(payload: dict[str, Any], name: str) -> str:
    """Render Job label requirements, including manually selected Pods."""
    labels = _selector_from_match_labels(payload)
    terms = [labels] if labels else []
    expressions = payload.get("spec", {}).get("selector", {}).get("matchExpressions", [])
    for expression in expressions:
        key, operator = expression["key"], expression["operator"]
        if operator in {"In", "NotIn"}:
            terms.append(f"{key} {operator.lower()} ({','.join(expression['values'])})")
        elif operator == "Exists":
            terms.append(key)
        elif operator == "DoesNotExist":
            terms.append(f"!{key}")
        else:
            raise ValueError("The Job has an unsupported Pod selector.")
    return ",".join(terms) or f"job-name={name}"


def _owned_job_pod(pod: dict[str, Any], job_uid: str) -> bool:
    """Check the Pod UID and its controller's Job UID."""
    metadata = pod.get("metadata", {})
    uid = metadata.get("uid")
    return (
        isinstance(uid, str)
        and bool(uid)
        and any(
            reference.get("kind") == "Job"
            and reference.get("uid") == job_uid
            and reference.get("controller") is True
            for reference in metadata.get("ownerReferences", [])
        )
    )


def _capture_owned_job_pod(
    client: _KubernetesServiceAccountClient,
    bundle_dir: Path,
    namespace: str,
    identity: dict[str, Any],
    job_uid: str,
    tail_lines: int,
) -> None:
    """Keep logs only while the name refers to the selected Pod incarnation."""
    name = identity["name"]
    path = f"/api/v1/namespaces/{namespace}/pods/{name}"

    def confirm_pod() -> dict[str, Any] | None:
        try:
            pod = client.request(path)
        except KubernetesApiError as error:
            if error.status_code != 404:
                raise
            return None
        current = pod.get("metadata", {})
        if (
            current.get("name") != name
            or current.get("uid") != identity["uid"]
            or not _owned_job_pod(pod, job_uid)
        ):
            return None
        return pod

    pod = confirm_pod()
    if pod is None:
        return
    # Kubernetes log requests resolve a Pod name again. Check the UID after the logs.
    with TemporaryDirectory(prefix="pod-capture-", dir=bundle_dir) as temporary:
        pending = Path(temporary)
        _capture_pod_logs(client, pending, namespace, pod, tail_lines)
        if confirm_pod() is not None:
            for artifact in pending.iterdir():
                artifact.replace(bundle_dir / artifact.name)


def capture_workload_bundle(
    client: _KubernetesServiceAccountClient,
    bundle_dir: Path,
    namespace: str,
    *,
    resource_type: Literal["deployment", "job", "statefulset"],
    resource_name: str,
    tail_lines: int,
    expected_job_uid: str | None = None,
) -> bool:
    """Capture one Job or controller plus its selected dependents and Pod logs.

    Controllers without ``matchLabels`` retain only their primary JSON artifact because
    related resources cannot be selected safely.

    Args:
        client: Authenticated read-only Kubernetes API client.
        bundle_dir: Local directory receiving JSON and log artifacts.
        namespace: Namespace containing the workload.
        resource_type: Supported Job, Deployment, or StatefulSet kind.
        resource_name: Workload name used for the API read.
        tail_lines: Maximum current or previous log lines requested per container.
        expected_job_uid: Confirm this Job UID before collecting its artifacts.

    Returns:
        True when the workload is captured. False when the expected Job UID differs.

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
    job_uid = None
    if resource_type == "job":
        job_uid = payload.get("metadata", {}).get("uid")
        if not isinstance(job_uid, str) or not job_uid:
            raise ValueError("The captured Job has no UID.")
        if expected_job_uid is not None and job_uid != expected_job_uid:
            return False
        selector = _job_pod_selector(payload, resource_name)
    else:
        selector = _selector_from_match_labels(payload)
    _write_json(
        bundle_dir / f"{resource_type}.json",
        payload,
        create_parents=True,
        sort_keys=True,
    )
    if not selector:
        return True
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
    _capture_selected_pods(client, bundle_dir, namespace, selector, tail_lines, job_uid)
    return True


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
    job_uid: str | None,
) -> None:
    """Capture the selected Pod list and materialize every selected Pod's logs.

    Args:
        client: Authenticated read-only Kubernetes API client.
        bundle_dir: Local directory receiving JSON and log artifacts.
        namespace: Namespace containing the Pods.
        selector: Exact label selector already scoped to one workload.
        tail_lines: Maximum current or previous log lines requested per container.
        job_uid: Use this Job UID to confirm each selected Pod's controller.
    """

    pods_payload = client.request(
        f"/api/v1/namespaces/{namespace}/pods",
        query={"labelSelector": selector},
    )
    pods = pods_payload.get("items", [])
    if job_uid is not None:
        pods = [pod for pod in pods if _owned_job_pod(pod, job_uid)]
        pods_payload = {**pods_payload, "items": pods}
    _write_json(
        bundle_dir / "pods.json",
        pods_payload,
        create_parents=True,
        sort_keys=True,
    )
    for pod in pods:
        identity = pod.get("metadata", {})
        if not (pod_name := identity.get("name")):
            continue
        if job_uid is None:
            pod_payload = client.request(f"/api/v1/namespaces/{namespace}/pods/{pod_name}")
            _capture_pod_logs(client, bundle_dir, namespace, pod_payload, tail_lines)
        else:
            _capture_owned_job_pod(
                client, bundle_dir, namespace, identity, job_uid, tail_lines
            )


__all__ = [
    "capture_pod_bundle",
    "capture_workload_bundle",
]
