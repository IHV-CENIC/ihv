"""Materialize local artifacts for Python-native Kubernetes failure-log bundles.

Workload traversal supplies an authenticated read-only client and Pod payloads. This module
owns text serialization and current or previous container-log artifacts for one Pod.
Canonical JSON persistence belongs to :mod:`common.io.json_helpers`; workload selection and S3
upload policy remain outside this owner.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from k8s.failure_logging.failure_log_upload_settings import slugify_path_component
from common.io.json_helpers import write_json as _write_json
from k8s.runtime.k8s_service_account import (
    KubernetesServiceAccountClient as _KubernetesServiceAccountClient,
)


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
    client: _KubernetesServiceAccountClient,
    bundle_dir: Path,
    namespace: str,
    pod_payload: dict[str, Any],
    tail_lines: int,
) -> None:
    """Materialize Pod JSON plus current and previous init and regular container logs.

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
    _write_json(
        bundle_dir / f"{slugify_path_component(pod_name)}-pod.json",
        pod_payload,
        create_parents=True,
        sort_keys=True,
    )
    spec = pod_payload.get("spec", {})
    for container in [*spec.get("containers", []), *spec.get("initContainers", [])]:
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


__all__ = ["capture_pod_logs", "write_text"]
