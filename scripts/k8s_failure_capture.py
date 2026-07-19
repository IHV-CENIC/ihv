"""Kubernetes API capture helpers for failure-log bundles."""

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

from scripts.failure_log_upload import slugify_path_component


def write_json(path: Path, payload: Any) -> None:
    """Write a JSON bundle artifact with stable formatting."""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_text(path: Path, content: str) -> None:
    """Write a text bundle artifact as UTF-8."""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


@dataclass(frozen=True)
class KubernetesClient:
    """Minimal Kubernetes API client bound to an in-cluster service account."""

    base_url: str
    token: str
    context: ssl.SSLContext

    @classmethod
    def from_environment(cls) -> "KubernetesClient":
        """Build a client from the current pod's service-account mount."""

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
        """Perform one authenticated GET request against the Kubernetes API."""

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
    """Build a Kubernetes label selector from a workload ``matchLabels`` block."""

    labels = payload.get("spec", {}).get("selector", {}).get("matchLabels", {})
    return ",".join(f"{key}={value}" for key, value in labels.items())


def pod_names_from_list(payload: dict[str, Any]) -> list[str]:
    """Return named pods from a Kubernetes list response in API order."""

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
    """Capture pod JSON plus current and previous logs for each container."""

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
    """Capture Job JSON, the matching pod list, and logs for every Job pod."""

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
    """Capture API JSON and current/previous container logs for one pod."""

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
    """Capture a Deployment or StatefulSet bundle with matching pods and dependents."""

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
