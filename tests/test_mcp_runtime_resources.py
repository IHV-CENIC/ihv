"""Resource-boundary coverage for the always-on MCP server and batch indexer."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]


def _documents(relative_path: str) -> list[dict[str, Any]]:
    """Load non-empty Kubernetes YAML documents from a repository path."""

    return [
        document
        for document in yaml.safe_load_all((REPO_ROOT / relative_path).read_text())
        if document is not None
    ]


def test_mcp_api_uses_cpu_while_batch_indexing_owns_the_gpu() -> None:
    """Keep a GPU out of the idle API and on the bounded ingestion Job."""

    deployment = next(
        document
        for document in _documents("mcp/k8s/mcp-gpu.yaml")
        if document["kind"] == "Deployment" and document["metadata"]["name"] == "ihv-mcp"
    )
    pod_spec = deployment["spec"]["template"]["spec"]
    api = deployment["spec"]["template"]["spec"]["containers"][0]
    api_env = {entry["name"]: entry.get("value") for entry in api["env"]}
    assert api_env["EMBEDDING_CUDA"] == "0"
    assert api_env["HYBRID_BM25_REFRESH_SECONDS"] == "21600"
    assert "nvidia.com/gpu" not in api["resources"]["requests"]
    assert "nvidia.com/gpu" not in api["resources"]["limits"]
    assert api["resources"] == {
        "requests": {"cpu": "1", "memory": "2Gi"},
        "limits": {"cpu": "1200m", "memory": "2400Mi"},
    }
    qdrant_affinity = pod_spec["affinity"]["podAffinity"][
        "requiredDuringSchedulingIgnoredDuringExecution"
    ][0]
    assert qdrant_affinity == {
        "labelSelector": {"matchLabels": {"app": "qdrant"}},
        "topologyKey": "kubernetes.io/hostname",
    }

    cronjob = next(
        document
        for document in _documents("mcp/k8s/reference-ingest-cronjob.yaml")
        if document["kind"] == "CronJob"
    )
    job_spec = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    indexer = job_spec["containers"][0]
    indexer_env = {entry["name"]: entry.get("value") for entry in indexer["env"]}
    assert indexer_env["EMBEDDING_CUDA"] == "1"
    assert indexer["resources"]["requests"]["nvidia.com/gpu"] == "1"
    assert indexer["resources"]["limits"]["nvidia.com/gpu"] == "1"

    payload_indexer = next(
        container
        for container in job_spec["initContainers"]
        if container["name"] == "ensure-qdrant-payload-indexes"
    )
    payload_index_script = payload_indexer["args"][0]
    assert "for field_name in chunk_level doc_id" in payload_index_script
    assert "/collections/ihv_chunks/index?wait=true" in payload_index_script
    assert payload_indexer["resources"] == {
        "requests": {"cpu": "50m", "memory": "64Mi"},
        "limits": {"cpu": "50m", "memory": "64Mi"},
    }
