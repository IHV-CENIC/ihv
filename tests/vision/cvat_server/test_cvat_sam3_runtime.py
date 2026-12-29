"""Regression coverage for the CVAT Helm values, SAM3 shim manifest, and server image."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from tests.support.image_pin_support import OUR_REGISTRY, assert_pinned
from tests.support.k8s_manifest_support import manifest_documents, pod_spec_of

REPO_ROOT = Path(__file__).resolve().parents[3]


def _resources() -> dict[tuple[str, str], dict[str, Any]]:
    """Return the SAM3 manifest documents indexed by kind and name."""
    manifest = REPO_ROOT / "vision" / "k8s" / "cvat-sam3-shim.yaml"
    documents = manifest_documents(manifest)
    return {
        (document["kind"], document["metadata"]["name"]): document for document in documents
    }


def _cvat_values() -> dict[str, Any]:
    """Load the CVAT Helm overrides that target the SAM3 shim."""
    values = REPO_ROOT / "vision" / "cvat" / "k8s" / "cvat-values.yaml"
    return yaml.safe_load(values.read_text())


def test_server_probes_allow_a_healthy_backend_to_answer() -> None:
    """Allow the measured healthy response time within the existing probe cadence."""
    server = _cvat_values()["cvat"]["backend"]["server"]
    assert server["readinessProbe"]["timeoutSeconds"] == 5
    assert server["livenessProbe"]["timeoutSeconds"] == 5


def _cvat_sitecustomize() -> str:
    """Load the image-owned startup extension for I360 MP4 containers."""
    source = REPO_ROOT / "vision" / "cvat" / "server" / "sitecustomize.py"
    return source.read_text()


def _cvat_server_dockerfile() -> str:
    """Load the custom CVAT server image recipe."""
    dockerfile = REPO_ROOT / "vision" / "cvat" / "k8s" / "Dockerfile.cvat-server"
    return dockerfile.read_text()


def _import_worker_liveness_patch() -> dict[str, Any]:
    """Load the post-Helm import-worker health-check override."""
    manifest = REPO_ROOT / "vision" / "cvat" / "k8s" / "cvat-import-worker-liveness-patch.yaml"
    return yaml.safe_load(manifest.read_text())


def test_cvat_serverless_gateway_preserves_sam3_and_stages_yolo_detectors() -> None:
    """Keep SAM3 model synchronization intact behind the aggregated CVAT endpoint."""
    deployment = _resources()[("Deployment", "cvat-sam3-shim")]
    pod_spec = pod_spec_of(deployment)
    sync = next(
        container
        for container in pod_spec["initContainers"]
        if container["name"] == "sync-sam3-model"
    )
    runtime = pod_spec["containers"][0]
    sync_env = {entry["name"]: entry["value"] for entry in sync["env"]}
    runtime_env = {entry["name"]: entry["value"] for entry in runtime["env"]}

    assert deployment["spec"]["replicas"] == 0
    assert sync["envFrom"] == [{"secretRef": {"name": "s3-credentials"}}]
    assert sync_env["SAM3_S3_PREFIX"] == "_cvat/models/sam3"
    assert runtime["envFrom"] == [{"secretRef": {"name": "s3-credentials"}}]
    assert runtime_env["SAM3_S3_PREFIX"] == "_cvat/models/sam3"

    backend_env = {
        entry["name"]: entry["value"]
        for entry in _cvat_values()["cvat"]["backend"]["additionalEnv"]
    }
    assert backend_env["CVAT_NUCLIO_HOST"] == "cvat-serverless-gateway"
    assert backend_env["CVAT_NUCLIO_PORT"] == "8070"
    assert _cvat_values()["nuclio"]["enabled"] is False


def test_cvat_limits_idle_workers_and_keeps_i360_imports_alive() -> None:
    """Park idle imports while retaining resilient active I360 capacity."""
    backend = _cvat_values()["cvat"]["backend"]
    baseline_resources = {
        "requests": {"cpu": "1", "memory": "2Gi"},
        "limits": {"cpu": "1", "memory": "2Gi"},
    }
    assert backend["initializer"]["resources"] == baseline_resources
    assert backend["server"]["resources"] == {
        "requests": {"cpu": "999m", "memory": "2043Mi"},
        "limits": {"cpu": "1", "memory": "2Gi"},
    }

    workers = backend["worker"]
    for worker_name in ("chunks", "export"):
        worker = workers[worker_name]
        assert worker["replicas"] == 1
        assert worker["resources"] == baseline_resources
    assert {key: workers["import"][key] for key in ("replicas", "resources")} == {
        "replicas": 0,
        "resources": {
            "requests": {"cpu": "4", "memory": "8Gi"},
            "limits": {"cpu": "4", "memory": "8Gi"},
        },
    }
    probe = pod_spec_of(_import_worker_liveness_patch())["containers"][0]["livenessProbe"]
    assert probe["exec"]["command"] == [
        "python",
        "manage.py",
        "workerprobe",
        "import",
        "--expected-num-workers",
        "1",
    ]
    assert probe["timeoutSeconds"] == 60
    assert probe["failureThreshold"] == 5

    deployment = _resources()[("Deployment", "cvat-sam3-shim")]
    runtime = pod_spec_of(deployment)["containers"][0]
    assert deployment["spec"]["replicas"] == 0
    assert runtime["resources"] == {
        "requests": {"cpu": "4", "memory": "24Gi", "nvidia.com/gpu": "1"},
        "limits": {"cpu": "4", "memory": "24Gi", "nvidia.com/gpu": "1"},
    }

    deploy_script = (REPO_ROOT / "vision" / "cvat" / "scripts" / "deploy_cvat.sh").read_text()
    assert '"              cpu: 1m\\n",' in deploy_script
    assert '"              memory: 5Mi\\n",' in deploy_script
    assert '"              cpu: 200m\\n",' in deploy_script
    assert '"              memory: \\"429496730\\"\\n",' in deploy_script
    assert "cvat-import-worker-liveness-patch.yaml" in deploy_script
    assert "create configmap cvat-import-worker-autoscaler" not in deploy_script
    assert "cvat-import-worker-autoscaler.yaml" in deploy_script


def test_cvat_bakes_insv_support_and_mounts_only_ihv_sources_read_only() -> None:
    """Keep I360 support in the CVAT image instead of a runtime source ConfigMap."""
    backend = _cvat_values()["cvat"]["backend"]
    server = backend["server"]
    volumes = {volume["name"]: volume for volume in server["additionalVolumes"]}
    mounts = {mount["name"]: mount for mount in server["additionalVolumeMounts"]}
    assert not backend.get("additionalVolumes")
    assert not backend.get("additionalVolumeMounts")
    importer = backend["worker"]["import"]
    assert importer["additionalVolumes"] == server["additionalVolumes"]
    assert importer["additionalVolumeMounts"] == server["additionalVolumeMounts"]
    for name, worker in backend["worker"].items():
        if name != "import":
            assert all(v["name"] != "ihv-data" for v in worker.get("additionalVolumes", []))
            assert all(
                m["name"] != "ihv-data" for m in worker.get("additionalVolumeMounts", [])
            )

    sitecustomize = _cvat_sitecustomize()
    assert "import mimetypes" in sitecustomize
    assert "import importlib.abc" not in sitecustomize
    assert "from cvat.apps.engine.mime_types import mimetypes" not in sitecustomize
    assert 'mimetypes.add_type("video/mp4", ".insv")' in sitecustomize
    assert "_CvatDataMetaPatchFinder" not in sitecustomize
    dockerfile = _cvat_server_dockerfile()
    assert (
        "COPY vision/cvat/server/sitecustomize.py /opt/ihv-cvat/sitecustomize.py" in dockerfile
    )
    assert "ENV PYTHONPATH=/opt/ihv-cvat:/home/django" in dockerfile
    assert_pinned(backend["image"], OUR_REGISTRY + "cvat-server-ihv")
    assert backend["tag"] == ""
    assert _cvat_values()["imagePullSecrets"] == [{"name": "gitlab-registry-push"}]
    assert "cvat-insv-mime" not in volumes
    assert "cvat-insv-mime" not in mounts
    assert volumes["ihv-data"] == {
        "name": "ihv-data",
        "persistentVolumeClaim": {"claimName": "ihv-data-cephfs-west-v1", "readOnly": True},
    }
    assert mounts["ihv-data"] == {
        "name": "ihv-data",
        "mountPath": "/home/django/share",
        "readOnly": True,
    }
    assert backend["permissionFix"]["paths"] == [
        "/home/django/data",
        "/home/django/keys",
        "/home/django/logs",
    ]
    deploy_script = (REPO_ROOT / "vision" / "cvat" / "scripts" / "deploy_cvat.sh").read_text()
    assert 'apply -f "${YOLO_DIR}/k8s/cvat-insv-mime.yaml"' not in deploy_script
    assert "delete configmap cvat-insv-mime --ignore-not-found" in deploy_script
    assert "--server-side=true --force-conflicts" in deploy_script
    assert (
        'old = "{{ .Values.cvat.backend.image }}:{{ .Values.cvat.backend.tag }}"'
        in deploy_script
    )
    assert "if replacement_count != 11:" in deploy_script


def test_cvat_sam3_shim_exposes_both_cephfs_data_sets_read_only() -> None:
    """Keep SAM3 able to read IHV and CVAT data without modifying either claim."""
    deployment = _resources()[("Deployment", "cvat-sam3-shim")]
    pod_spec = pod_spec_of(deployment)
    claims = {
        volume["name"]: volume["persistentVolumeClaim"]
        for volume in pod_spec["volumes"]
        if "persistentVolumeClaim" in volume
    }
    runtime_mounts = {
        mount["name"]: mount for mount in pod_spec["containers"][0]["volumeMounts"]
    }

    assert claims["ihv-data"] == {"claimName": "ihv-data-cephfs-west-v1", "readOnly": True}
    assert claims["cvat-data"] == {"claimName": "cvat-backend-data-west-v1", "readOnly": True}
    assert runtime_mounts["ihv-data"] == {
        "name": "ihv-data",
        "mountPath": "/data/ihv",
        "readOnly": True,
    }
    assert runtime_mounts["cvat-data"] == {
        "name": "cvat-data",
        "mountPath": "/data/cvat",
        "readOnly": True,
    }


def test_cvat_sam3_shim_requires_a_pytorch_compatible_gpu() -> None:
    """Do not schedule SAM3 onto legacy GPUs unsupported by the bundled PyTorch.

    Each term also excludes the sam3-gpu hosts of the node registry, because the terms are
    alternatives: a term without the list would let the shim onto a host with a failed GPU.
    """
    deployment = _resources()[("Deployment", "cvat-sam3-shim")]
    affinity = pod_spec_of(deployment)["affinity"]
    terms = affinity["nodeAffinity"]["requiredDuringSchedulingIgnoredDuringExecution"]
    terms = terms["nodeSelectorTerms"]
    excluded = [
        [e for e in term["matchExpressions"] if e["key"] == "kubernetes.io/hostname"]
        for term in terms
    ]
    gpu_terms = [
        {
            "matchExpressions": [
                e for e in term["matchExpressions"] if e["key"] != "kubernetes.io/hostname"
            ]
        }
        for term in terms
    ]

    assert [[e["operator"] for e in term] for term in excluded] == [["NotIn"], ["NotIn"]]
    assert excluded[0] == excluded[1]
    manifest = (REPO_ROOT / "vision" / "k8s" / "cvat-sam3-shim.yaml").read_text()
    assert manifest.count("values: # node-exclusions: sam3-gpu") == 2
    assert gpu_terms == [
        {
            "matchExpressions": [
                {
                    "key": "nvidia.com/gpu.compute.major",
                    "operator": "In",
                    "values": ["7"],
                },
                {
                    "key": "nvidia.com/gpu.compute.minor",
                    "operator": "In",
                    "values": ["5"],
                },
            ]
        },
        {
            "matchExpressions": [
                {
                    "key": "nvidia.com/gpu.compute.major",
                    "operator": "In",
                    "values": ["8", "9", "10", "12"],
                }
            ]
        },
    ]


def test_cvat_sam3_service_and_local_model_volume_are_declared() -> None:
    """Keep the CVAT endpoint backed by fast node-local S3-synchronized storage."""
    resources = _resources()
    service = resources[("Service", "cvat-sam3-shim")]
    deployment = resources[("Deployment", "cvat-sam3-shim")]
    volumes = {volume["name"]: volume for volume in pod_spec_of(deployment)["volumes"]}

    assert service["spec"]["ports"] == [
        {"name": "http", "port": 8070, "protocol": "TCP", "targetPort": "http"}
    ]
    assert volumes["sam3-model"] == {"name": "sam3-model", "emptyDir": {"sizeLimit": "12Gi"}}
