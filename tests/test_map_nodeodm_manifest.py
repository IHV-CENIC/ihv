"""Deployment contracts for the in-namespace bounded NodeODM service."""

from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).parents[1]


def _resources() -> dict[str, dict]:
    """Load the NodeODM manifest objects, keyed by kind and name."""

    documents = yaml.safe_load_all((ROOT / "map/k8s/nodeodm.yaml").read_text(encoding="utf-8"))
    return {
        document["kind"] + "/" + document["metadata"]["name"]: document
        for document in documents
    }


def test_nodeodm_has_a_single_bounded_api_worker_and_durable_task_storage() -> None:
    """The API must not recreate a multi-job, resource-heavy processing pool."""

    resources = _resources()
    deployment = resources["Deployment/nodeodm"]
    container = deployment["spec"]["template"]["spec"]["containers"][0]

    assert deployment["metadata"]["namespace"] == "ihv-cenic"
    assert deployment["spec"]["replicas"] == 1
    assert deployment["spec"]["strategy"]["type"] == "Recreate"
    assert deployment["spec"]["selector"]["matchLabels"] == {"app": "nodeodm"}
    assert deployment["spec"]["template"]["spec"]["automountServiceAccountToken"] is False
    assert container["image"].startswith("opendronemap/nodeodm@sha256:")
    assert container["args"] == [
        "--port",
        "3000",
        "--parallel_queue_processing",
        "1",
        "--max_images",
        "512",
        "--max_concurrency",
        "4",
        "--max_runtime",
        "720",
        "--cleanup_tasks_after",
        "10080",
        "--cleanup_uploads_after",
        "1440",
    ]
    assert container["resources"]["requests"] == {
        "cpu": "4",
        "memory": "16Gi",
        "ephemeral-storage": "20Gi",
    }
    assert container["resources"]["limits"] == {
        "cpu": "4",
        "memory": "16Gi",
        "ephemeral-storage": "20Gi",
    }
    assert container["volumeMounts"] == [{"name": "task-data", "mountPath": "/var/www/data"}]
    assert deployment["spec"]["template"]["spec"]["volumes"] == [
        {"name": "task-data", "persistentVolumeClaim": {"claimName": "nodeodm-results-pvc"}}
    ]


def test_nodeodm_service_and_pvcs_have_the_expected_boundaries() -> None:
    """Raw archives are not NodeODM tasks, while the service selects the live worker."""

    resources = _resources()
    images = resources["PersistentVolumeClaim/nodeodm-images-pvc"]
    results = resources["PersistentVolumeClaim/nodeodm-results-pvc"]
    service = resources["Service/nodeodm-service"]
    deployment = resources["Deployment/nodeodm"]

    assert images["spec"]["resources"]["requests"]["storage"] == "50Gi"
    assert results["spec"]["resources"]["requests"]["storage"] == "500Gi"
    assert (
        images["spec"]["storageClassName"]
        == results["spec"]["storageClassName"]
        == "rook-ceph-block"
    )
    assert service["metadata"]["namespace"] == "ihv-cenic"
    assert service["spec"]["type"] == "ClusterIP"
    assert service["spec"]["selector"] == deployment["spec"]["selector"]["matchLabels"]
    assert service["spec"]["ports"] == [
        {"name": "http", "protocol": "TCP", "port": 3000, "targetPort": "http"}
    ]
    for probe_name in ("startupProbe", "readinessProbe", "livenessProbe"):
        assert container_probe_path(deployment, probe_name) == "/info"


def container_probe_path(deployment: dict, probe_name: str) -> str:
    """Read one HTTP health path from the only NodeODM container."""

    container = deployment["spec"]["template"]["spec"]["containers"][0]
    return container[probe_name]["httpGet"]["path"]
