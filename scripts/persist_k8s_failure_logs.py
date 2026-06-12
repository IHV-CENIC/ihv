"""Capture Kubernetes failure triage via the API and upload the bundle to S3."""

from __future__ import annotations

import argparse
import hashlib
import hmac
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


DEFAULT_ENDPOINT = "https://s3-west.nrp-nautilus.io"


def slugify_path_component(raw: str) -> str:
    """Return a filesystem-safe path component."""

    cleaned = [
        character if character.isalnum() or character in "._-" else "-"
        for character in raw
    ]
    value = "".join(cleaned).strip("-")
    return value or "unknown"


def write_json(path: Path, payload: Any) -> None:
    """Write JSON output with stable formatting."""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_text(path: Path, content: str) -> None:
    """Write UTF-8 text to the requested path."""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


@dataclass(frozen=True)
class KubernetesClient:
    """Minimal Kubernetes API client bound to the in-cluster service account."""

    base_url: str
    token: str
    context: ssl.SSLContext

    @classmethod
    def from_environment(cls) -> "KubernetesClient":
        """Build a client from the pod service account environment."""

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


@dataclass(frozen=True)
class S3Uploader:
    """Upload local files to one S3-compatible bucket using SigV4."""

    endpoint_url: str
    bucket: str
    access_key_id: str
    secret_access_key: str
    region: str = "us-east-1"

    def upload_directory(self, directory: Path, prefix: str) -> None:
        """Upload every file beneath one local directory."""

        for path in sorted(directory.rglob("*")):
            if path.is_file():
                relative_path = "/".join(path.relative_to(directory).parts)
                self.upload_file(path, f"{prefix.rstrip('/')}/{relative_path}")

    def upload_file(self, path: Path, object_key: str) -> None:
        """Upload one file with SigV4 authentication."""

        payload = path.read_bytes()
        parsed = urllib.parse.urlparse(self.endpoint_url)
        host = parsed.netloc
        canonical_uri = f"/{self.bucket}/{urllib.parse.quote(object_key, safe='/')}"
        timestamp = datetime.now(timezone.utc)
        amz_date = timestamp.strftime("%Y%m%dT%H%M%SZ")
        date_stamp = timestamp.strftime("%Y%m%d")
        payload_hash = hashlib.sha256(payload).hexdigest()
        canonical_headers = (
            f"host:{host}\n"
            f"x-amz-content-sha256:{payload_hash}\n"
            f"x-amz-date:{amz_date}\n"
        )
        signed_headers = "host;x-amz-content-sha256;x-amz-date"
        canonical_request = "\n".join(
            [
                "PUT",
                canonical_uri,
                "",
                canonical_headers,
                signed_headers,
                payload_hash,
            ]
        )
        credential_scope = f"{date_stamp}/{self.region}/s3/aws4_request"
        string_to_sign = "\n".join(
            [
                "AWS4-HMAC-SHA256",
                amz_date,
                credential_scope,
                hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
            ]
        )
        signature = hmac.new(
            self._signing_key(date_stamp),
            string_to_sign.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        authorization = (
            "AWS4-HMAC-SHA256 "
            f"Credential={self.access_key_id}/{credential_scope}, "
            f"SignedHeaders={signed_headers}, "
            f"Signature={signature}"
        )
        request = urllib.request.Request(
            url=f"{self.endpoint_url.rstrip('/')}{canonical_uri}",
            data=payload,
            method="PUT",
            headers={
                "Authorization": authorization,
                "Host": host,
                "x-amz-content-sha256": payload_hash,
                "x-amz-date": amz_date,
            },
        )
        with urllib.request.urlopen(request, timeout=60):
            return

    def _signing_key(self, date_stamp: str) -> bytes:
        """Return the derived SigV4 signing key."""

        key_date = hmac.new(
            ("AWS4" + self.secret_access_key).encode("utf-8"),
            date_stamp.encode("utf-8"),
            hashlib.sha256,
        ).digest()
        key_region = hmac.new(key_date, self.region.encode("utf-8"), hashlib.sha256).digest()
        key_service = hmac.new(key_region, b"s3", hashlib.sha256).digest()
        return hmac.new(key_service, b"aws4_request", hashlib.sha256).digest()


def selector_from_match_labels(payload: dict[str, Any]) -> str:
    """Build a label selector from a workload's matchLabels block."""

    labels = payload.get("spec", {}).get("selector", {}).get("matchLabels", {})
    return ",".join(f"{key}={value}" for key, value in labels.items())


def pod_names_from_list(payload: dict[str, Any]) -> list[str]:
    """Return the pod names from a Kubernetes list payload."""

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
    """Capture current and previous logs for every container in one pod."""

    pod_name = pod_payload.get("metadata", {}).get("name", "unknown-pod")
    write_json(bundle_dir / f"{slugify_path_component(pod_name)}-pod.json", pod_payload)
    for container in pod_payload.get("spec", {}).get("containers", []):
        container_name = container.get("name", "container")
        base_name = (
            f"{slugify_path_component(pod_name)}-"
            f"{slugify_path_component(container_name)}"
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
    """Capture API JSON and pod logs for one Job."""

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
    """Capture API JSON and logs for one pod."""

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
    """Capture a deployment or statefulset JSON plus matching pods and dependents."""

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
    """Parse the CLI arguments for the Python persistence helper."""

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
    """Capture Kubernetes diagnostics and upload the resulting bundle to S3."""

    args = parse_args()
    bundle_dir = (
        Path(args.include_dir)
        if args.include_dir
        else Path(tempfile.mkdtemp(prefix="ihv-k8s-failure-logs."))
    )
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    bucket = os.environ.get("LOG_S3_BUCKET", "ihv-cenic")
    prefix = os.environ.get("LOG_S3_PREFIX", "_logs")
    endpoint_url = (
        os.environ.get("LOG_S3_ENDPOINT_URL")
        or os.environ.get("S3_ENDPOINT_URL")
        or DEFAULT_ENDPOINT
    )
    access_key_id = os.environ.get("AWS_ACCESS_KEY_ID", "")
    secret_access_key = os.environ.get("AWS_SECRET_ACCESS_KEY", "")
    write_text(
        bundle_dir / "metadata.env",
        "\n".join(
            [
                f"resource_type={args.resource_type}",
                f"resource_name={args.resource_name}",
                f"namespace={args.namespace}",
                f"reason={args.reason}",
                f"timestamp={timestamp}",
                f"bucket={bucket}",
                f"prefix={prefix}",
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

    if not access_key_id or not secret_access_key:
        raise SystemExit("Missing AWS_ACCESS_KEY_ID or AWS_SECRET_ACCESS_KEY for S3 upload")

    uploader = S3Uploader(
        endpoint_url=endpoint_url,
        bucket=bucket,
        access_key_id=access_key_id,
        secret_access_key=secret_access_key,
        region=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"),
    )
    object_prefix = "/".join(
        [
            prefix.strip("/"),
            slugify_path_component(args.resource_type),
            slugify_path_component(args.namespace),
            slugify_path_component(args.resource_name),
            timestamp,
        ]
    )
    uploader.upload_directory(bundle_dir, object_prefix)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
