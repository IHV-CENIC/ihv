"""Capture Kubernetes failure triage through the API and upload the bundle to S3.

This helper is the Python-native companion to the shell failure-log collector used by wrapped
cluster jobs. It runs inside a Kubernetes pod, reads the mounted service-account token and CA,
captures JSON resources plus container logs, writes a local bundle, and uploads that bundle to
an S3-compatible endpoint with path-style SigV4 requests.
"""

from __future__ import annotations

import argparse
import json
import os
import ssl
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from failure_log_upload import FailureLogUploadSettings, slugify_path_component


def write_json(path: Path, payload: Any) -> None:
    """Write a JSON bundle artifact with stable formatting.

    Args:
        path: Destination artifact path inside the failure-log bundle.
        payload: JSON-serializable value to write.
    """

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_text(path: Path, content: str) -> None:
    """Write a text bundle artifact as UTF-8.

    Args:
        path: Destination artifact path inside the failure-log bundle.
        content: Text content to write exactly as provided.
    """

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


@dataclass(frozen=True)
class KubernetesClient:
    """Minimal Kubernetes API client bound to an in-cluster service account.

    Attributes:
        base_url: Kubernetes API origin, usually derived from service environment variables.
        token: Bearer token read from the mounted service-account secret.
        context: TLS context configured with the mounted cluster CA.
    """

    base_url: str
    token: str
    context: ssl.SSLContext

    @classmethod
    def from_environment(cls) -> "KubernetesClient":
        """Build a client from the current pod's service-account mount.

        Missing token or CA files propagate as ``OSError`` so wrapper jobs fail clearly when
        they are not running with the expected Kubernetes service account.

        Returns:
            Client configured for the in-cluster Kubernetes API.

        Raises:
            OSError: If the service-account token or CA certificate cannot be read.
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

        JSON responses are decoded to Python objects, non-JSON responses are decoded text, and
        Kubernetes HTTP errors become ``RuntimeError`` values that preserve status, path, and
        response body.

        Args:
            path: Absolute Kubernetes API path beginning with ``/``.
            query: Optional query parameters encoded into the request URL.
            response_json: Whether to decode the response body as JSON.
            accept_header: Optional explicit ``Accept`` header. Defaults to JSON when
                ``response_json`` is true.

        Returns:
            Decoded JSON response, decoded text response, or an empty dictionary for empty JSON
            responses.

        Raises:
            RuntimeError: If Kubernetes returns an HTTP error response.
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
        payload: Kubernetes workload payload containing ``spec.selector.matchLabels``.

    Returns:
        Comma-separated label selector, or an empty string when no match labels exist.
    """

    labels = payload.get("spec", {}).get("selector", {}).get("matchLabels", {})
    return ",".join(f"{key}={value}" for key, value in labels.items())


def pod_names_from_list(payload: dict[str, Any]) -> list[str]:
    """Return named pods from a Kubernetes list response in API order.

    Args:
        payload: Kubernetes list response containing zero or more ``items``.

    Returns:
        Pod names in the order returned by the API, excluding unnamed entries.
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

    Log retrieval failures are written into the corresponding log artifact instead of aborting
    the rest of the bundle, which keeps partial diagnostics available after container restarts
    or missing previous-log streams.

    Args:
        client: Kubernetes API client used for pod log requests.
        bundle_dir: Local bundle directory where pod JSON and log files are written.
        namespace: Kubernetes namespace that owns the pod.
        pod_payload: Pod API payload whose containers should be captured.
        tail_lines: Maximum number of log lines requested from each container stream.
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
        client: Kubernetes API client used for resource and log requests.
        bundle_dir: Local bundle directory where artifacts are written.
        namespace: Kubernetes namespace that owns the Job.
        resource_name: Job name to inspect.
        tail_lines: Maximum number of log lines requested from each pod container.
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
        client: Kubernetes API client used for pod and log requests.
        bundle_dir: Local bundle directory where artifacts are written.
        namespace: Kubernetes namespace that owns the pod.
        resource_name: Pod name to inspect.
        tail_lines: Maximum number of log lines requested from each container stream.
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

    ``related_path`` and ``related_output`` let the caller use the same code for ReplicaSets
    behind Deployments and ControllerRevisions behind StatefulSets.

    Args:
        client: Kubernetes API client used for resource and log requests.
        bundle_dir: Local bundle directory where artifacts are written.
        namespace: Kubernetes namespace that owns the controller.
        resource_type: Controller type, either ``deployment`` or ``statefulset``.
        resource_name: Controller resource name to inspect.
        related_path: Apps API collection name for related controller-owned resources.
        related_output: Bundle filename for the related-resource JSON payload.
        tail_lines: Maximum number of log lines requested from each pod container.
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


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for the target resource and bundle options.

    Returns:
        Parsed namespace with resource target, reason, log tail, and optional include-dir.
    """

    parser = argparse.ArgumentParser()
    parser.add_argument("resource_type", choices=["job", "pod", "deployment", "statefulset"])
    parser.add_argument("resource_name")
    parser.add_argument(
        "namespace",
        nargs="?",
        default=os.environ.get("K8S_NAMESPACE", "ihv-cenic"),
    )
    parser.add_argument("--reason", default="unknown")
    parser.add_argument("--tail", type=int, default=2000)
    parser.add_argument("--include-dir")
    return parser.parse_args()


def main() -> int:
    """Capture Kubernetes diagnostics and upload the resulting bundle to S3.

    The command writes ``metadata.env`` before resource capture starts, then uploads the bundle
    beneath ``<prefix>/<resource-type>/<namespace>/<resource-name>/<timestamp>/``.
    Missing S3 credentials raise ``SystemExit``. Kubernetes and upload failures propagate so
    the wrapping job can surface a failed persistence attempt.

    Returns:
        Process exit code. ``0`` means capture and upload completed.

    Raises:
        SystemExit: If required S3 credentials are missing.
    """

    args = parse_args()
    bundle_dir = (
        Path(args.include_dir)
        if args.include_dir
        else Path(tempfile.mkdtemp(prefix="ihv-k8s-failure-logs."))
    )
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    upload_settings = FailureLogUploadSettings.from_environment()
    write_text(
        bundle_dir / "metadata.env",
        "\n".join(
            [
                f"resource_type={args.resource_type}",
                f"resource_name={args.resource_name}",
                f"namespace={args.namespace}",
                f"reason={args.reason}",
                f"timestamp={timestamp}",
                f"bucket={upload_settings.bucket}",
                f"prefix={upload_settings.prefix}",
            ]
        )
        + "\n",
    )

    client = KubernetesClient.from_environment()
    if args.resource_type == "job":
        capture_job_bundle(client, bundle_dir, args.namespace, args.resource_name, args.tail)
    elif args.resource_type == "pod":
        capture_pod_bundle(client, bundle_dir, args.namespace, args.resource_name, args.tail)
    elif args.resource_type == "deployment":
        capture_controller_bundle(
            client,
            bundle_dir,
            args.namespace,
            args.resource_type,
            args.resource_name,
            "replicasets",
            "replicasets.json",
            args.tail,
        )
    else:
        capture_controller_bundle(
            client,
            bundle_dir,
            args.namespace,
            args.resource_type,
            args.resource_name,
            "controllerrevisions",
            "controllerrevisions.json",
            args.tail,
        )

    upload_settings.require_credentials()
    uploader = upload_settings.uploader()
    object_prefix = upload_settings.object_prefix(
        args.resource_type,
        args.namespace,
        args.resource_name,
        timestamp,
    )
    uploader.upload_directory(bundle_dir, object_prefix)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
