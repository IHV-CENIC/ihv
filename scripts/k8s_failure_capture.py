"""Capture Kubernetes API resources and container logs into failure-log bundles.

The Python-native persistence command supplies a bundle directory and target identity. This
module owns in-cluster authentication, read-only API requests, stable artifact names, and
resource-specific capture; upload policy remains outside this owner.
"""

from __future__ import annotations

import json
import os
import ssl
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scripts.failure_log_upload_settings import slugify_path_component


def write_json(path: Path, payload: Any) -> None:
    """Write a JSON bundle artifact with stable formatting.

    Args:
        path: Destination artifact path whose parent directories may not exist.
        payload: JSON-serializable resource or list response.

    Raises:
        OSError: If the destination cannot be created or written.
        TypeError: If the payload is not JSON serializable.
    """

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_text(path: Path, content: str) -> None:
    """Write a text bundle artifact as UTF-8.

    Args:
        path: Destination artifact path whose parent directories may not exist.
        content: Text to persist without normalization.

    Raises:
        OSError: If the destination cannot be created or written.
    """

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


@dataclass(frozen=True)
class KubernetesClient:
    """Perform read-only Kubernetes API requests with an in-cluster service account.

    Attributes:
        base_url: Kubernetes API origin including its HTTPS port.
        token: Bearer token read from the projected service-account mount.
        context: TLS context anchored to the projected cluster CA.
    """

    base_url: str
    token: str
    context: ssl.SSLContext

    @classmethod
    def from_environment(cls) -> "KubernetesClient":
        """Build a client from the current pod's service-account mount.

        Returns:
            Client configured for the discovered Kubernetes service endpoint.

        Raises:
            OSError: If the projected token or CA file cannot be read.
        """

        token = (
            Path("/var/run/secrets/kubernetes.io/serviceaccount/token")
            .read_text(encoding="utf-8")
            .strip()
        )
        context = ssl.create_default_context(
            cafile="/var/run/secrets/kubernetes.io/serviceaccount/ca.crt"
        )
        host = os.environ.get("KUBERNETES_SERVICE_HOST", "kubernetes.default.svc")
        port = os.environ.get("KUBERNETES_SERVICE_PORT_HTTPS", "443")
        return cls(base_url=f"https://{host}:{port}", token=token, context=context)

    def request(
        self,
        path: str,
        *,
        query: dict[str, str] | None = None,
        response_json: bool = True,
        accept_header: str | None = None,
    ) -> Any:
        """Perform one authenticated GET request against the Kubernetes API.

        Args:
            path: Absolute Kubernetes API path beginning with ``/``.
            query: Optional query parameters encoded onto the request URL.
            response_json: Whether to decode the response as JSON instead of text.
            accept_header: Optional explicit ``Accept`` value. JSON is requested by default.

        Returns:
            Decoded JSON data when ``response_json`` is true, otherwise decoded response text.

        Raises:
            RuntimeError: If the Kubernetes API returns an HTTP error.
            urllib.error.URLError: If the Kubernetes API cannot be reached.
            json.JSONDecodeError: If a requested JSON response is malformed.
        """

        query_string = ""
        if query:
            query_string = "?" + urllib.parse.urlencode(query)
        headers: dict[str, str] = {"Authorization": f"Bearer {self.token}"}
        if accept_header is not None:
            headers["Accept"] = accept_header
        elif response_json:
            headers["Accept"] = "application/json"
        request = urllib.request.Request(
            url=f"{self.base_url}{path}{query_string}",
            headers=headers,
            method="GET",
        )
        try:
            with urllib.request.urlopen(request, context=self.context, timeout=20) as response:
                body = response.read()
        except urllib.error.HTTPError as exc:
            message = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"HTTP {exc.code} for {path}: {message}") from exc
        if response_json:
            return json.loads(body.decode("utf-8")) if body else {}
        return body.decode("utf-8", errors="replace")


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


def capture_pod_logs(
    client: KubernetesClient,
    bundle_dir: Path,
    namespace: str,
    pod_payload: dict[str, Any],
    tail_lines: int,
) -> None:
    """Capture pod JSON plus current and previous logs for each container.

    Log-request HTTP errors become artifact text so one missing previous log does not abort the
    remaining bundle. Filesystem and non-HTTP transport errors still propagate.

    Args:
        client: Authenticated read-only Kubernetes API client.
        bundle_dir: Local directory receiving JSON and log artifacts.
        namespace: Namespace containing the pod.
        pod_payload: Full Pod API response.
        tail_lines: Maximum current or previous log lines requested per container.
    """

    pod_name = pod_payload.get("metadata", {}).get("name", "unknown-pod")
    write_json(bundle_dir / f"{slugify_path_component(pod_name)}-pod.json", pod_payload)
    for container in pod_payload.get("spec", {}).get("containers", []):
        container_name = container.get("name", "container")
        base_name = (
            f"{slugify_path_component(pod_name)}-{slugify_path_component(container_name)}"
        )
        for previous, suffix in ((False, "logs"), (True, "previous-logs")):
            params = {
                "container": container_name,
                "timestamps": "true",
                "tailLines": str(tail_lines),
            }
            if previous:
                params["previous"] = "true"
            try:
                content = client.request(
                    f"/api/v1/namespaces/{namespace}/pods/{pod_name}/log",
                    query=params,
                    response_json=False,
                    accept_header="*/*",
                )
            except RuntimeError as exc:
                content = f"ERROR: {exc}\n"
            write_text(bundle_dir / f"{base_name}-{suffix}.txt", content)


def capture_job_bundle(
    client: KubernetesClient,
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
    write_json(bundle_dir / "job.json", job_payload)
    pods_payload = client.request(
        f"/api/v1/namespaces/{namespace}/pods",
        query={"labelSelector": f"job-name={resource_name}"},
    )
    write_json(bundle_dir / "pods.json", pods_payload)
    for pod_name in pod_names_from_list(pods_payload):
        pod_payload = client.request(f"/api/v1/namespaces/{namespace}/pods/{pod_name}")
        capture_pod_logs(client, bundle_dir, namespace, pod_payload, tail_lines)


def capture_pod_bundle(
    client: KubernetesClient,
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
    capture_pod_logs(client, bundle_dir, namespace, pod_payload, tail_lines)


def capture_controller_bundle(
    client: KubernetesClient,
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
    write_json(bundle_dir / f"{resource_type}.json", payload)
    selector = selector_from_match_labels(payload)
    if selector:
        related_payload = client.request(
            f"/apis/apps/v1/namespaces/{namespace}/{related_path}",
            query={"labelSelector": selector},
        )
        write_json(bundle_dir / related_output, related_payload)
        pods_payload = client.request(
            f"/api/v1/namespaces/{namespace}/pods",
            query={"labelSelector": selector},
        )
        write_json(bundle_dir / "pods.json", pods_payload)
        for pod_name in pod_names_from_list(pods_payload):
            pod_payload = client.request(f"/api/v1/namespaces/{namespace}/pods/{pod_name}")
            capture_pod_logs(client, bundle_dir, namespace, pod_payload, tail_lines)


__all__ = [
    "KubernetesClient",
    "capture_controller_bundle",
    "capture_job_bundle",
    "capture_pod_bundle",
    "capture_pod_logs",
    "pod_names_from_list",
    "selector_from_match_labels",
    "write_json",
    "write_text",
]
