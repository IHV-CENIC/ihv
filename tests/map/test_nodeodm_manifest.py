"""Deployment contracts for the in-namespace bounded NodeODM service."""

from __future__ import annotations

from pathlib import Path

from tests.support.image_pin_support import assert_pinned
from tests.support.k8s_manifest_support import manifest_documents, pod_spec_of


ROOT = Path(__file__).parents[2]


def _resources() -> dict[str, dict]:
    """Load the NodeODM manifest objects, keyed by kind and name."""

    return {
        document["kind"] + "/" + document["metadata"]["name"]: document
        for document in manifest_documents(ROOT / "map/k8s/nodeodm.yaml")
    }


def test_nodeodm_has_a_single_bounded_api_worker_and_durable_task_storage() -> None:
    """The API must not recreate a multi-job, resource-heavy processing pool."""

    resources = _resources()
    deployment = resources["Deployment/nodeodm"]
    container = pod_spec_of(deployment)["containers"][0]

    assert deployment["metadata"]["namespace"] == "ihv-cenic"
    # Parked at 0 on December 29, 2026: nothing submits to it. It never runs more than one.
    assert deployment["spec"]["replicas"] == 0
    assert deployment["spec"]["strategy"]["type"] == "Recreate"
    assert deployment["spec"]["selector"]["matchLabels"] == {"app": "nodeodm"}
    assert pod_spec_of(deployment)["automountServiceAccountToken"] is False
    assert_pinned(container["image"], "opendronemap/nodeodm")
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
    assert pod_spec_of(deployment)["volumes"] == [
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

    container = pod_spec_of(deployment)["containers"][0]
    return container[probe_name]["httpGet"]["path"]
