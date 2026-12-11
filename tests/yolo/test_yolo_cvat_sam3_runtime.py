"""Regression coverage for the live CVAT SAM3 runtime manifest."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
from typing import Any

import pytest
import yaml

from k8s.nodes.cluster_node_exclusions import MANIFEST, load_manifest
from yolo.scripts.cvat_import_worker_autoscaler import (
    desired_replicas,
    main as run_import_autoscaler,
    replica_count_from_scale,
)

AUTOSCALER = "yolo.scripts.cvat_import_worker_autoscaler"


REPO_ROOT = Path(__file__).resolve().parents[2]


def _resources() -> dict[tuple[str, str], dict[str, Any]]:
    """Return the SAM3 manifest documents indexed by kind and name."""
    manifest = REPO_ROOT / "yolo" / "k8s" / "cvat-sam3-shim.yaml"
    documents = yaml.safe_load_all(manifest.read_text())
    return {
        (document["kind"], document["metadata"]["name"]): document
        for document in documents
        if document is not None
    }


def _cvat_values() -> dict[str, Any]:
    """Load the CVAT Helm overrides that target the SAM3 shim."""
    values = REPO_ROOT / "yolo" / "k8s" / "cvat-values.yaml"
    return yaml.safe_load(values.read_text())


def test_server_probes_allow_a_healthy_backend_to_answer() -> None:
    """Allow the measured healthy response time within the existing probe cadence."""
    server = _cvat_values()["cvat"]["backend"]["server"]
    assert server["readinessProbe"]["timeoutSeconds"] == 5
    assert server["livenessProbe"]["timeoutSeconds"] == 5


def test_server_nginx_liveness_does_not_call_the_application(tmp_path: Path) -> None:
    """Keep nginx live during application failures and keep readiness end to end."""
    script = (REPO_ROOT / "yolo" / "scripts" / "deploy_cvat.sh").read_text()
    patch_header = (
        'python3 - "${CHART_WORKDIR}/cvat/templates/cvat_backend/server/deployment.yml"'
        " <<'PY'\n"
    )
    patch = script.split(patch_header, 1)[1].split("\nPY\n", 1)[0]
    template = tmp_path / "deployment.yml"
    template.write_text(
        """containers:
        - name: cvat-nginx
          imagePullPolicy: IfNotPresent
          {{- if $localValues.readinessProbe.enabled }}
          readinessProbe:
            httpGet:
              path: /api/server/about
              port: 8080
          {{- end }}
          {{- if $localValues.livenessProbe.enabled }}
          livenessProbe:
            httpGet:
              path: /api/server/about
              port: 8080
          {{- end }}
        - name: other
          livenessProbe:
            httpGet:
              path: /health
              port: 8080
"""
    )
    subprocess.run(
        [sys.executable, "-", str(template)], input=patch, text=True, check=True, timeout=5
    )
    rendered = "\n".join(
        line
        for line in template.read_text().splitlines()
        if not line.lstrip().startswith("{{")
    )
    nginx, other = yaml.safe_load(rendered)["containers"]
    assert nginx["readinessProbe"] == {"httpGet": {"path": "/api/server/about", "port": 8080}}
    assert nginx["livenessProbe"] == {"tcpSocket": {"port": 8080}}
    assert other["livenessProbe"] == {"httpGet": {"path": "/health", "port": 8080}}


def _cvat_sitecustomize() -> str:
    """Load the image-owned startup extension for I360 MP4 containers."""
    source = REPO_ROOT / "yolo" / "cvat_server" / "sitecustomize.py"
    return source.read_text()


def _cvat_server_dockerfile() -> str:
    """Load the custom CVAT server image recipe."""
    dockerfile = REPO_ROOT / "yolo" / "k8s" / "Dockerfile.cvat-server"
    return dockerfile.read_text()


def _import_worker_liveness_patch() -> dict[str, Any]:
    """Load the post-Helm import-worker health-check override."""
    manifest = REPO_ROOT / "yolo" / "k8s" / "cvat-import-worker-liveness-patch.yaml"
    return yaml.safe_load(manifest.read_text())


def _import_worker_autoscaler() -> dict[tuple[str, str], dict[str, Any]]:
    """Load the queue-aware import autoscaler resources by kind and name."""
    manifest = REPO_ROOT / "yolo" / "k8s" / "cvat-import-worker-autoscaler.yaml"
    return {
        (document["kind"], document["metadata"]["name"]): document
        for document in yaml.safe_load_all(manifest.read_text())
        if document is not None
    }


def _i360_fisheye_frame_sampler() -> dict[str, Any]:
    """Load the standalone raw-fisheye frame extraction Job."""
    manifest = REPO_ROOT / "yolo" / "k8s" / "i360-fisheye-frame-sampler.yaml"
    return yaml.safe_load(manifest.read_text())


def test_cvat_serverless_gateway_preserves_sam3_and_stages_yolo_detectors() -> None:
    """Keep SAM3 model synchronization intact behind the aggregated CVAT endpoint."""
    deployment = _resources()[("Deployment", "cvat-sam3-shim")]
    pod_spec = deployment["spec"]["template"]["spec"]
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
    probe = _import_worker_liveness_patch()["spec"]["template"]["spec"]["containers"][0][
        "livenessProbe"
    ]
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
    runtime = deployment["spec"]["template"]["spec"]["containers"][0]
    assert deployment["spec"]["replicas"] == 0
    assert runtime["resources"] == {
        "requests": {"cpu": "4", "memory": "24Gi", "nvidia.com/gpu": "1"},
        "limits": {"cpu": "4", "memory": "24Gi", "nvidia.com/gpu": "1"},
    }

    deploy_script = (REPO_ROOT / "yolo" / "scripts" / "deploy_cvat.sh").read_text()
    assert '"              cpu: 1m\\n",' in deploy_script
    assert '"              memory: 5Mi\\n",' in deploy_script
    assert '"              cpu: 200m\\n",' in deploy_script
    assert '"              memory: \\"429496730\\"\\n",' in deploy_script
    assert "cvat-import-worker-liveness-patch.yaml" in deploy_script
    assert "create configmap cvat-import-worker-autoscaler" not in deploy_script
    assert "cvat-import-worker-autoscaler.yaml" in deploy_script


def test_cvat_import_autoscaler_is_queue_and_active_job_aware() -> None:
    """Scale the singular import worker without terminating an active RQ job."""
    resources = _import_worker_autoscaler()
    role = resources[("Role", "cvat-import-worker-autoscaler")]
    cronjob = resources[("CronJob", "cvat-import-worker-autoscaler")]
    pod_spec = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    container = pod_spec["containers"][0]
    source = (REPO_ROOT / "yolo" / "scripts" / "cvat_import_worker_autoscaler.py").read_text()

    assert role["rules"] == [
        {
            "apiGroups": ["apps"],
            "resources": ["deployments/scale"],
            "resourceNames": ["cvat-backend-worker-import"],
            "verbs": ["get", "patch"],
        }
    ]
    assert cronjob["spec"]["schedule"] == "* * * * *"
    assert cronjob["spec"]["concurrencyPolicy"] == "Forbid"
    assert cronjob["spec"]["jobTemplate"]["spec"]["activeDeadlineSeconds"] == 300
    assert pod_spec["serviceAccountName"] == "cvat-import-worker-autoscaler"
    assert {v["name"] for v in pod_spec["volumes"]} == {"failure-code", "failure-temporary"}
    assert not any("persistentVolumeClaim" in v for v in pod_spec["volumes"])
    assert "ihv-operations@sha256:" in container["image"]
    assert pod_spec["affinity"]["nodeAffinity"][
        "requiredDuringSchedulingIgnoredDuringExecution"
    ]["nodeSelectorTerms"][0]["matchExpressions"] == [
        {
            "key": "kubernetes.io/hostname",
            "operator": "NotIn",
            "values": load_manifest(MANIFEST)["profiles"]["cvat-autoscaler"],
        }
    ]
    assert container["resources"] == {
        "requests": {"cpu": "50m", "memory": "64Mi"},
        "limits": {"cpu": "50m", "memory": "64Mi"},
    }
    assert '"rq:queue:import"' in source
    assert '"rq:wip:import"' in source
    assert '"rq:scheduled:import"' in source
    assert "time.sleep" in source
    # The scale request reads its namespace only from this variable.
    assert {
        "name": "POD_NAMESPACE",
        "valueFrom": {"fieldRef": {"fieldPath": "metadata.namespace"}},
    } in container["env"]

    assert desired_replicas(queued=0, active=0, scheduled=0) == 0
    assert desired_replicas(queued=1, active=0, scheduled=0) == 1
    assert desired_replicas(queued=0, active=1, scheduled=0) == 1
    # CVAT 2.77.0 and later retry a failed import from the RQ scheduled registry. Only a
    # running import worker's scheduler moves that retry back to the queue.
    assert desired_replicas(queued=0, active=0, scheduled=1) == 1
    with pytest.raises(ValueError, match="cannot be negative"):
        desired_replicas(queued=0, active=0, scheduled=-1)
    assert replica_count_from_scale({"spec": {}}) == 0
    assert replica_count_from_scale({"spec": {"replicas": 1}}) == 1


@pytest.mark.parametrize(
    ("counts", "current", "patched"),
    [((1, 0, 0), 0, 1), ((0, 1, 0), 1, None), ((0, 0, 0), 1, 0)],
    ids=["scale-up", "steady", "scale-down"],
)
def test_cvat_import_autoscaler_patches_only_a_changed_scale(
    monkeypatch, capsys, counts: tuple[int, int, int], current: int, patched: int | None
) -> None:
    """Read the scale with the shared client and merge-patch only a different count."""

    requests: list[tuple[str, dict[str, Any]]] = []

    class Client:
        """Record each scale request and return the current replica count."""

        def request(self, path: str, **kwargs: Any) -> dict[str, Any]:
            requests.append((path, kwargs))
            return {"spec": {"replicas": current}}

    monkeypatch.setenv("POD_NAMESPACE", "fixture-ns")
    monkeypatch.setenv("CVAT_IMPORT_IDLE_CONFIRM_SECONDS", "0")
    monkeypatch.delenv("CVAT_IMPORT_DEPLOYMENT", raising=False)
    monkeypatch.setattr(f"{AUTOSCALER}._queue_counts", lambda: counts)
    client_factory = f"{AUTOSCALER}.KubernetesServiceAccountClient.from_environment"
    monkeypatch.setattr(client_factory, Client)

    assert run_import_autoscaler() == 0

    path = "/apis/apps/v1/namespaces/fixture-ns/deployments/cvat-backend-worker-import/scale"
    shared = {"content_type": "application/merge-patch+json", "timeout": 15}
    expected = [(path, {"method": "GET", "payload": None, **shared})]
    if patched is not None:
        expected.append(
            (path, {"method": "PATCH", "payload": {"spec": {"replicas": patched}}, **shared})
        )
    assert requests == expected
    evidence = json.loads(capsys.readouterr().out)
    assert evidence["changed"] is (patched is not None)
    assert evidence["from_replicas"] == current


def test_cvat_check_uses_a_single_pod_for_optional_sam3_smoke_checks() -> None:
    """Avoid execing into the short-lived smoke Pod before it has started."""
    script = (REPO_ROOT / "yolo" / "scripts" / "check_cvat.sh").read_text()

    assert 'SAM3_SHIM_REQUIRED="${SAM3_SHIM_REQUIRED:-0}"' in script
    assert "expected parked cvat-sam3-shim to have zero replicas" in script
    assert 'smoke_checks+="' in script
    assert '--command -- sh -ceu "${smoke_checks}"' in script
    assert 'exec "${SMOKE_POD}"' not in script


def test_cvat_image_build_waits_until_the_build_job_deadline() -> None:
    """Report a slow but healthy build as a success, not as a timeout.

    On December 7 the SAM3 image was still publishing when a 60-minute wait ended. The wait
    script returns early when the Job fails, so a long wait delays only a hung Job.
    """
    script = (REPO_ROOT / "yolo/scripts/build_cvat_runtime_image_in_k8s.sh").read_text()
    defaults = (REPO_ROOT / "k8s/images/k8s_image_build_resources.sh").read_text()

    assert ': "${IMAGE_BUILD_DEADLINE_SECONDS:=14400}"' in defaults
    assert 'WAIT_TIMEOUT="${WAIT_TIMEOUT:-${IMAGE_BUILD_DEADLINE_SECONDS:-14400}s}"' in script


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
        "COPY yolo/cvat_server/sitecustomize.py /opt/ihv-cvat/sitecustomize.py" in dockerfile
    )
    assert "ENV PYTHONPATH=/opt/ihv-cvat:/home/django" in dockerfile
    assert backend["image"].endswith(
        "/cvat-server-ihv@sha256:f4cd5d345afe7684384b43729a8bc3654b7e9b7989a8ccb36cd4e861e3be8ff6"
    )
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
    deploy_script = (REPO_ROOT / "yolo" / "scripts" / "deploy_cvat.sh").read_text()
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
    pod_spec = deployment["spec"]["template"]["spec"]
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
    """Do not schedule SAM3 onto legacy GPUs unsupported by the bundled PyTorch."""
    deployment = _resources()[("Deployment", "cvat-sam3-shim")]
    affinity = deployment["spec"]["template"]["spec"]["affinity"]
    terms = affinity["nodeAffinity"]["requiredDuringSchedulingIgnoredDuringExecution"]
    terms = terms["nodeSelectorTerms"]

    assert terms == [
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


def test_cvat_operator_cli_reads_its_token_only_from_the_namespace_secret() -> None:
    """Keep the reproducible CLI authenticated without committing credentials."""
    script = (REPO_ROOT / "yolo" / "scripts" / "cvat_cli.sh").read_text()
    configure_script = (REPO_ROOT / "yolo" / "scripts" / "configure_cvat_cli.sh").read_text()
    readme = (REPO_ROOT / "yolo" / "README.md").read_text()

    assert 'SECRET_NAME="${CVAT_CLI_SECRET:-cvat-cli-access}"' in script
    assert (
        'CVAT_ACCESS_TOKEN="$(k8s_secret_value "${NAMESPACE}" "${SECRET_NAME}" access-token)"'
        in script
    )
    assert 'server-host "${SERVER_HOST}"' in script
    assert 'organization_args=(--organization "${ORGANIZATION}")' in script
    assert "# Purpose: Run a CVAT CLI command" in script
    assert "CVAT_CLI_TOKEN_NAME" in configure_script
    assert "tail -n 1" in configure_script
    assert "^[A-Za-z0-9]{8}\\.[A-Za-z0-9]{32}$" in configure_script
    assert "# Side effects: Revokes the previous dedicated access token" in configure_script
    assert "yolo/scripts/cvat_cli.sh task ls" in readme
    assert "## CVAT Operator CLI" in readme
    assert "CVAT imports the image data asynchronously" in readme


def test_seed_task_creators_keep_each_source_representation_explicit() -> None:
    """Keep M3M and raw-I360 seed tasks separately reproducible."""
    from yolo.scripts.create_vineyard_semantic_seed_task import (
        DEFAULT_FLIGHTS,
        select_evenly,
    )
    from yolo.scripts.create_vineyard_i360_semantic_seed_task import (
        DEFAULT_CLOUD_STORAGE_ID,
        DEFAULT_FRAME_COUNT,
        DEFAULT_FRAME_PREFIX,
        DEFAULT_SEGMENT_SIZE,
        frame_paths,
    )

    labels_path = REPO_ROOT / "yolo/config/vineyard-semantic.cvat-labels.json"
    labels = json.loads(labels_path.read_text())

    assert DEFAULT_FLIGHTS == (
        "IHV/SORTED/BLOCKS/G/2026-03-03/m3m/DJI_202603031411_002",
        "IHV/SORTED/BLOCKS/F/2026-07-15/m3m/DJI_202607151133_004",
    )
    assert [label["name"] for label in labels] == [
        "canopy",
        "ground_soil",
        "sky_road",
        "trellis_row",
    ]
    assert select_evenly([str(index) for index in range(10)], 4) == ["0", "3", "6", "9"]
    assert DEFAULT_CLOUD_STORAGE_ID == 2
    assert DEFAULT_FRAME_COUNT == 178
    assert DEFAULT_FRAME_PREFIX == "seed/i360/VID_20260717_164253_00_006-fisheye-v1/frames"
    assert DEFAULT_SEGMENT_SIZE == 60
    assert frame_paths(DEFAULT_FRAME_PREFIX, 2) == [
        "_cvat/seed/i360/VID_20260717_164253_00_006-fisheye-v1/frames/raw-fisheye-000001.png",
        "_cvat/seed/i360/VID_20260717_164253_00_006-fisheye-v1/frames/raw-fisheye-000002.png",
    ]
    client = (REPO_ROOT / "yolo" / "scripts" / "cvat_seed_task_client.py").read_text()
    assert '"--image_quality"' in client
    assert '"--segment_size"' in client
    assert '"--use_cache"' in client
    assert '"--cloud_storage_id"' in client
    m3m_creator = (
        REPO_ROOT / "yolo" / "scripts" / "create_vineyard_semantic_seed_task.py"
    ).read_text()
    i360_creator = (
        REPO_ROOT / "yolo" / "scripts" / "create_vineyard_i360_semantic_seed_task.py"
    ).read_text()
    assert 'source="remote"' in m3m_creator
    assert "cloud_storage_id=arguments.cloud_storage_id" in m3m_creator
    assert 'source="remote"' in i360_creator
    assert "cloud_storage_id=arguments.cloud_storage_id" in i360_creator


def test_i360_fisheye_frame_sampler_preserves_source_geometry() -> None:
    """Extract and publish a bounded lossless image set before CVAT import."""
    sampler = _i360_fisheye_frame_sampler()
    prefetch, extract = sampler["spec"]["template"]["spec"]["initContainers"]
    publish = sampler["spec"]["template"]["spec"]["containers"][0]

    assert sampler["metadata"]["name"] == "i360-fisheye-frame-sampler"
    assert sampler["spec"]["backoffLimit"] == 0
    assert sampler["spec"]["activeDeadlineSeconds"] == 21600
    assert "IHV/SORTED/BLOCKS/Cc/2026-07-17/i360/20260717_164253_006" in prefetch["args"][0]
    assert 'destination="/work/i360-fisheye-source/' in prefetch["args"][0]
    assert prefetch["envFrom"] == [{"secretRef": {"name": "s3-credentials"}}]
    assert extract["resources"] == {
        "requests": {"cpu": "8", "memory": "16Gi", "ephemeral-storage": "64Gi"},
        "limits": {"cpu": "8", "memory": "16Gi", "ephemeral-storage": "64Gi"},
    }
    assert sampler["spec"]["template"]["spec"]["volumes"] == [
        {"name": "work", "emptyDir": {"sizeLimit": "60Gi"}}
    ]
    for container in (prefetch, extract, publish):
        assert container["resources"]["limits"]["ephemeral-storage"] == "64Gi"
    assert "select='not(mod(n\\\\,300))'" in extract["args"][0]
    assert '"${frames}/raw-fisheye-%06d.png"' in extract["args"][0]
    assert 'test "${frame_count}" = "178"' in extract["args"][0]
    assert "raw-dual-fisheye" in extract["args"][0]
    assert publish["env"][2] == {
        "name": "S3_PREFIX",
        "value": "_cvat/seed/i360/VID_20260717_164253_00_006-fisheye-v1",
    }
    assert 'test "${published_count}" = "178"' in publish["args"][0]
    assert 'aws ${endpoint_args} s3 sync "${workdir}" "${destination}"' in publish["args"][0]


def test_cvat_sam3_service_and_local_model_volume_are_declared() -> None:
    """Keep the CVAT endpoint backed by fast node-local S3-synchronized storage."""
    resources = _resources()
    service = resources[("Service", "cvat-sam3-shim")]
    deployment = resources[("Deployment", "cvat-sam3-shim")]
    volumes = {
        volume["name"]: volume for volume in deployment["spec"]["template"]["spec"]["volumes"]
    }

    assert service["spec"]["ports"] == [
        {"name": "http", "port": 8070, "protocol": "TCP", "targetPort": "http"}
    ]
    assert volumes["sam3-model"] == {"name": "sam3-model", "emptyDir": {"sizeLimit": "12Gi"}}
