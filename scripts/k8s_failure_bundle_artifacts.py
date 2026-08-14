"""Materialize local artifacts for Python-native Kubernetes failure-log bundles.

Workload traversal supplies an authenticated read-only client and Pod payloads. This module
owns stable JSON and text serialization plus current and previous container-log artifacts for
one Pod; workload selection and S3 upload policy remain outside this owner.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scripts.failure_log_upload_settings import slugify_path_component
from scripts.k8s_failure_capture_client import KubernetesClient as _KubernetesClient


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


def capture_pod_logs(
    client: _KubernetesClient,
    bundle_dir: Path,
    namespace: str,
    pod_payload: dict[str, Any],
    tail_lines: int,
) -> None:
    """Materialize Pod JSON plus current and previous logs for each container.

    Log-request HTTP errors become artifact text so one missing previous log does not abort the
    remaining bundle. Filesystem and non-HTTP transport errors still propagate.

    Args:
        client: Authenticated read-only Kubernetes API client.
        bundle_dir: Local directory receiving JSON and log artifacts.
        namespace: Namespace containing the Pod.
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


__all__ = ["capture_pod_logs", "write_json", "write_text"]
