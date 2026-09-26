"""Kubernetes state machine for CVAT initiated dense semantic runs."""

from __future__ import annotations

import json
import os
import threading
import time

from botocore.exceptions import ClientError
from kubernetes import client, config
from kubernetes.client.exceptions import ApiException

from yolo.semantic_launcher.contracts import OUTPUT_ROOT, output_prefix, shards
from yolo.semantic_launcher.storage import client as s3_client, read_json as read_s3_json

NAMESPACE = os.environ.get("POD_NAMESPACE", "ihv-cenic")
IMAGE = os.environ["SEMANTIC_LAUNCHER_IMAGE"]
GPU_IMAGE = (
    "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/sam3-jupyterhub"
    "@sha256:20fcd296ed74150d42de26a5dab9319bd9257394cbca6354b9e45a17176f30b7"
)
RUNTIME_KEY = "_cvat/tests/sam3/semantic-i360-p-20260724/runtime/sam3-runtime-2345a4ad.tar.gz"
MODEL_KEY = "_cvat/models/sam3/sam3.pt"

config.load_incluster_config() if os.environ.get(
    "KUBERNETES_SERVICE_HOST"
) else config.load_kube_config()
# Kubernetes client 36's generated API expects BearerToken, while its in-cluster
# loader still writes the service account credential under authorization.
configuration = client.Configuration.get_default_copy()
if "BearerToken" not in configuration.api_key and "authorization" in configuration.api_key:
    configuration.api_key["BearerToken"] = configuration.api_key["authorization"]
    client.Configuration.set_default(configuration)
BATCH = client.BatchV1Api()
CORE = client.CoreV1Api()


def read_json(key: str) -> dict | None:
    try:
        return read_s3_json(s3_client(), key)
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
            return None
        raise


def inspection_manifest(identifier: str) -> dict | None:
    return read_json(f"{OUTPUT_ROOT}/inspections/{identifier}/manifest.json")


def run_manifest(identifier: str) -> dict | None:
    return read_json(f"{output_prefix(identifier)}/manifest.json")


def result_manifest(identifier: str) -> dict | None:
    return read_json(f"{output_prefix(identifier)}/result.json")


def _env(name: str, value: str) -> dict:
    return {"name": name, "value": value}


def _secret_env():
    return [{"secretRef": {"name": "s3-credentials"}}]


def _resources(cpu: str, memory: str, ephemeral: str, *, gpu: bool = False):
    values = {"cpu": cpu, "memory": memory, "ephemeral-storage": ephemeral}
    if gpu:
        values["nvidia.com/gpu"] = "1"
    return {"requests": values, "limits": values}


def _plain_job(
    name: str,
    command: list[str],
    env: list[dict],
    *,
    scratch: bool = False,
    cvat: bool = False,
    indexed: int | None = None,
    parallelism: int = 1,
    image: str = IMAGE,
    profile_config_map: str = "semantic-launcher-profile",
) -> dict:
    container = {
        "name": "worker",
        "image": image,
        "imagePullPolicy": "IfNotPresent",
        "command": command,
        "env": [_env("AWS_EC2_METADATA_DISABLED", "true"), *env],
        "envFrom": _secret_env(),
        "resources": _resources("4" if scratch else "2", "12Gi" if scratch else "8Gi", "8Gi"),
        "volumeMounts": [{"name": "scratch", "mountPath": "/scratch"}] if scratch else [],
    }
    if cvat:
        container["env"].extend(
            [
                {
                    "name": "CVAT_ACCESS_TOKEN",
                    "valueFrom": {
                        "secretKeyRef": {"name": "cvat-cli-access", "key": "access-token"}
                    },
                },
                {
                    "name": "CVAT_SERVER_HOST",
                    "valueFrom": {
                        "secretKeyRef": {"name": "cvat-cli-access", "key": "server-host"}
                    },
                },
            ]
        )
        container["volumeMounts"].append(
            {"name": "labels", "mountPath": "/config", "readOnly": True}
        )
    volumes = (
        [{"name": "scratch", "persistentVolumeClaim": {"claimName": "map-direct-odm-scratch"}}]
        if scratch
        else []
    )
    if cvat:
        volumes.append({"name": "labels", "configMap": {"name": profile_config_map}})
    spec = {
        "backoffLimit": 2,
        "ttlSecondsAfterFinished": 604800,
        "template": {
            "metadata": {"labels": {"app.kubernetes.io/name": "semantic-launcher"}},
            "spec": {
                "restartPolicy": "Never",
                "imagePullSecrets": [{"name": "gitlab-registry-push"}],
                "containers": [container],
                "volumes": volumes,
            },
        },
    }
    if indexed is not None:
        spec.update(
            {"completionMode": "Indexed", "completions": indexed, "parallelism": parallelism}
        )
    return {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": name,
            "namespace": NAMESPACE,
            "labels": {"app.kubernetes.io/name": "semantic-launcher"},
        },
        "spec": spec,
    }


def _gpu_job(name: str, spec: dict, segment_shards: list[dict], parallelism: int) -> dict:
    prefix = output_prefix(spec["id"])
    script = """set -euo pipefail
mkdir -p /work/runtime
tar -xzf /work/sam3-runtime.tar.gz -C /work/runtime
python -m pip install --no-cache-dir --no-deps /work/runtime
python -m pip install --no-cache-dir --no-deps \
  'timm==1.0.30' 'ftfy==6.1.1' 'iopath==0.1.10' \
  'einops==0.8.2' 'pycocotools==2.0.11' \
  'zstandard==0.25.0' 'portalocker==4.4.0'
read -r STREAM_INDEX SEGMENT_START SEGMENT_END EXPECTED_SEGMENTS < <(
  python -c 'import json,os
x=json.loads(os.environ["SHARDS_JSON"])[int(os.environ["JOB_COMPLETION_INDEX"])]
print(x["stream"],x["start"],x["end"],x["count"])'
)
export STREAM_INDEX SEGMENT_START SEGMENT_END EXPECTED_SEGMENTS
python /scripts/worker.py
"""
    # The shard expression is fixed controller code; the JSON values contain integers only.
    shard_values = [
        {**item, "count": spec["segment_counts"][item["stream"]]} for item in segment_shards
    ]
    pod = {
        "restartPolicy": "Never",
        "imagePullSecrets": [{"name": "gitlab-registry-push"}],
        "affinity": {
            "nodeAffinity": {
                "requiredDuringSchedulingIgnoredDuringExecution": {
                    "nodeSelectorTerms": [
                        {
                            "matchExpressions": [
                                {
                                    "key": "nvidia.com/gpu.product",
                                    "operator": "In",
                                    "values": ["NVIDIA-A10"],
                                },
                                {
                                    "key": "kubernetes.io/hostname",
                                    "operator": "NotIn",
                                    "values": [
                                        "hcc-nrp-shor-c5809.unl.edu",
                                        "hcc-nrp-shor-c6017.unl.edu",
                                    ],
                                },
                            ]
                        }
                    ]
                }
            }
        },
        "initContainers": [
            {
                "name": "fetch-runtime-and-model",
                "image": "amazon/aws-cli:2.36.25",
                "command": ["sh", "-ceu"],
                "args": [
                    f"""aws --endpoint-url "$S3_ENDPOINT_URL" s3 cp \
  s3://ihv-cenic/{RUNTIME_KEY} /work/sam3-runtime.tar.gz --only-show-errors
aws --endpoint-url "$S3_ENDPOINT_URL" s3 cp \
  s3://ihv-cenic/{MODEL_KEY} /work/sam3.pt --only-show-errors
model_etag=$(aws --endpoint-url "$S3_ENDPOINT_URL" s3api head-object \
  --bucket ihv-cenic --key {MODEL_KEY} --query ETag --output text)
runtime_etag=$(aws --endpoint-url "$S3_ENDPOINT_URL" s3api head-object \
  --bucket ihv-cenic --key {RUNTIME_KEY} --query ETag --output text)
test "$(printf %s "$model_etag" | tr -d '\"')" = "$(printf %s "$MODEL_ETAG" | tr -d '\"')"
test "$(printf %s "$runtime_etag" | tr -d '\"')" = "$(printf %s "$RUNTIME_ETAG" | tr -d '\"')"
test -s /work/sam3-runtime.tar.gz && test -s /work/sam3.pt"""
                ],
                "envFrom": _secret_env(),
                "env": [
                    _env("MODEL_ETAG", spec["model_etag"]),
                    _env("RUNTIME_ETAG", spec["runtime_etag"]),
                ],
                "resources": _resources("2", "2Gi", "8Gi"),
                "volumeMounts": [{"name": "work", "mountPath": "/work"}],
            }
        ],
        "containers": [
            {
                "name": "infer",
                "image": spec["gpu_image"],
                "command": ["bash", "-ceu"],
                "args": [script],
                "env": [
                    _env("AWS_EC2_METADATA_DISABLED", "true"),
                    _env("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True"),
                    _env("SEMANTIC_OUTPUT_PREFIX", prefix),
                    _env("SEMANTIC_MEDIA_PREFIX", prefix),
                    _env("SEMANTIC_PROMPTS_PATH", "/scripts/prompts.json"),
                    _env("SEMANTIC_TRACK_WINDOW_FRAMES", "60"),
                    _env("SEMANTIC_MAX_OBJECTS", "32"),
                    _env("SHARDS_JSON", json.dumps(shard_values)),
                    {
                        "name": "JOB_COMPLETION_INDEX",
                        "valueFrom": {
                            "fieldRef": {
                                "fieldPath": (
                                    "metadata.annotations"
                                    "['batch.kubernetes.io/job-completion-index']"
                                )
                            }
                        },
                    },
                ],
                "envFrom": _secret_env(),
                "resources": _resources("4", "32Gi", "16Gi", gpu=True),
                "volumeMounts": [
                    {"name": "work", "mountPath": "/work"},
                    {"name": "script", "mountPath": "/scripts", "readOnly": True},
                ],
            }
        ],
        "volumes": [
            {"name": "work", "emptyDir": {"sizeLimit": "20Gi"}},
            {"name": "script", "configMap": {"name": f"semantic-profile-{spec['id']}"}},
        ],
    }
    return {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": name,
            "namespace": NAMESPACE,
            "labels": {
                "app.kubernetes.io/name": "semantic-launcher",
                "semantic-run": spec["id"],
            },
        },
        "spec": {
            "backoffLimit": 2,
            "completionMode": "Indexed",
            "completions": len(segment_shards),
            "parallelism": parallelism,
            "ttlSecondsAfterFinished": 604800,
            "template": {
                "metadata": {"labels": {"app.kubernetes.io/name": "semantic-launcher"}},
                "spec": pod,
            },
        },
    }


def _get_job(name: str):
    try:
        return BATCH.read_namespaced_job(name, NAMESPACE)
    except ApiException as exc:
        if exc.status == 404:
            return None
        raise


def _create_job(job: dict) -> None:
    if _get_job(job["metadata"]["name"]) is None:
        try:
            BATCH.create_namespaced_job(NAMESPACE, job)
        except ApiException as exc:
            if exc.status != 409:
                raise
            existing = _get_job(job["metadata"]["name"])
            if existing is None:
                raise
            expected = job["spec"]["template"]["spec"]["containers"][0]
            actual = existing.spec.template.spec.containers[0]
            labels = job["metadata"].get("labels", {})
            if (
                any(
                    existing.metadata.labels.get(key) != value for key, value in labels.items()
                )
                or actual.image != expected["image"]
                or (actual.command or []) != expected.get("command", [])
                or (actual.args or []) != expected.get("args", [])
            ):
                raise ValueError("existing Job differs from the requested stage") from exc


def _job_state(name: str) -> dict:
    job = _get_job(name)
    if job is None:
        return {"state": "queued", "name": name}
    status = job.status
    conditions = {item.type: item.status for item in status.conditions or []}
    state = (
        "failed"
        if conditions.get("Failed") == "True"
        else "complete"
        if conditions.get("Complete") == "True"
        else "running"
    )
    result = {
        "state": state,
        "name": name,
        "active": status.active or 0,
        "succeeded": status.succeeded or 0,
        "failed": status.failed or 0,
        "completions": job.spec.completions or 1,
        "parallelism": job.spec.parallelism or 0,
    }
    if state == "failed":
        result["error"] = next(
            (item.message for item in status.conditions or [] if item.type == "Failed"),
            "Job failed",
        )
        try:
            pods = CORE.list_namespaced_pod(
                NAMESPACE, label_selector=f"batch.kubernetes.io/job-name={name}"
            ).items
            pods.sort(key=lambda pod: pod.metadata.creation_timestamp, reverse=True)
            if pods:
                lines = CORE.read_namespaced_pod_log(
                    pods[0].metadata.name, NAMESPACE, tail_lines=25
                )
                result["log_tail"] = lines[-4000:]
        except ApiException:
            pass
    return result


def inspection_status(identifier: str) -> dict:
    manifest = inspection_manifest(identifier)
    job = _job_state(f"semantic-inspect-{identifier}")
    return {"state": "ready" if manifest else job["state"], "job": job, "manifest": manifest}


def create_inspection(identity: dict, identifier: str) -> None:
    if inspection_manifest(identifier):
        return
    name = f"semantic-inspect-{identifier}"
    current = _job_state(name)
    if current["state"] in ("failed", "complete"):
        BATCH.delete_namespaced_job(name, NAMESPACE, propagation_policy="Foreground")
        for _ in range(30):
            if _get_job(name) is None:
                break
            time.sleep(1)
        else:
            raise TimeoutError("previous video inspection could not be cleared")
    job = _plain_job(
        name,
        ["python", "-m", "yolo.semantic_launcher.media"],
        [
            _env("MEDIA_ACTION", "inspect"),
            _env("SOURCE_IDENTITY_JSON", json.dumps(identity)),
            _env("INSPECTION_ID", identifier),
        ],
        scratch=True,
    )
    _create_job(job)


def create_run(spec: dict, files: dict[str, bytes]) -> dict:
    name = f"semantic-run-{spec['id']}"
    profile_name = f"semantic-profile-{spec['id']}"
    profile_data = {key: value.decode() for key, value in files.items()}

    def profile_map():
        return CORE.read_namespaced_config_map(profile_name, NAMESPACE)

    try:
        profile = profile_map()
    except ApiException as exc:
        if exc.status != 404:
            raise
        try:
            CORE.create_namespaced_config_map(
                NAMESPACE,
                {
                    "metadata": {
                        "name": profile_name,
                        "labels": {"app.kubernetes.io/name": "semantic-launcher"},
                    },
                    "immutable": True,
                    "data": profile_data,
                },
            )
        except ApiException as conflict:
            if conflict.status != 409:
                raise
        profile = profile_map()
    if profile.data != profile_data:
        raise ValueError("existing run profile differs from the requested profile")

    try:
        old = CORE.read_namespaced_config_map(name, NAMESPACE)
    except ApiException as exc:
        if exc.status != 404:
            raise
        controls = {
            "parallelism": 4,
            "paused": False,
            "attempts": {"prepare": 1, "gpu": 1, "dirt": 1, "import": 1},
            "completed": {},
            "failed": {},
        }
        try:
            CORE.create_namespaced_config_map(
                NAMESPACE,
                {
                    "metadata": {
                        "name": name,
                        "labels": {
                            "app.kubernetes.io/name": "semantic-launcher",
                            "semantic-run": spec["id"],
                        },
                    },
                    "data": {
                        "spec.json": json.dumps(spec),
                        "controls.json": json.dumps(controls),
                    },
                },
            )
        except ApiException as conflict:
            if conflict.status != 409:
                raise
        old = CORE.read_namespaced_config_map(name, NAMESPACE)
    if json.loads(old.data["spec.json"]) != spec:
        raise ValueError("existing run ID has a different specification")
    return json.loads(old.data["controls.json"])


def load_run(identifier: str) -> tuple[dict, dict, object]:
    cm = CORE.read_namespaced_config_map(f"semantic-run-{identifier}", NAMESPACE)
    return json.loads(cm.data["spec.json"]), json.loads(cm.data["controls.json"]), cm


def active_run_for(inspection_id: str, streams: tuple[int, ...], profile: str) -> dict | None:
    """Resume an unfinished selection even after the launcher image changes."""
    maps = CORE.list_namespaced_config_map(
        NAMESPACE, label_selector="app.kubernetes.io/name=semantic-launcher"
    )
    matches = []
    for cm in maps.items:
        if not cm.metadata.name.startswith("semantic-run-"):
            continue
        spec = json.loads(cm.data["spec.json"])
        if (
            spec["inspection_id"] == inspection_id
            and spec["streams"] == list(streams)
            and spec["profile"] == profile
        ):
            matches.append(cm)
    latest = None
    for cm in sorted(matches, key=lambda item: item.metadata.creation_timestamp, reverse=True):
        identifier = cm.metadata.name.removeprefix("semantic-run-")
        current = status(identifier)
        if latest is None:
            latest = current
        if current["state"] not in ("ready_for_review", "failed"):
            return current
    return latest if latest and latest["state"] == "failed" else None


def update_controls(identifier: str, change: dict) -> dict:
    spec, controls, cm = load_run(identifier)
    if "parallelism" in change:
        count = change["parallelism"]
        if type(count) is not int or not 1 <= count <= 16:
            raise ValueError("parallel GPU workers must be between 1 and 16")
        controls["parallelism"] = count
    if "paused" in change:
        if type(change["paused"]) is not bool:
            raise ValueError("paused must be true or false")
        controls["paused"] = change["paused"]
    if "retry" in change:
        stage = change["retry"]
        if stage not in controls["attempts"]:
            raise ValueError("unknown stage")
        current = _job_state(_stage_name(identifier, stage, controls))
        attempt = controls["attempts"][stage]
        if controls.get("failed", {}).get(stage, {}).get("attempt") == attempt:
            current["state"] = "failed"
        elif controls.get("completed", {}).get(stage) == attempt:
            current["state"] = "complete"
        missing_output = (
            stage == "prepare"
            and run_manifest(identifier) is None
            or stage == "import"
            and (
                (result := result_manifest(identifier)) is None
                or len(result.get("tasks", [])) < len(spec["streams"])
            )
        )
        if current["state"] != "failed" and not (
            current["state"] == "complete" and missing_output
        ):
            raise ValueError("only a failed stage may be retried")
        controls["attempts"][stage] += 1
    cm.data["controls.json"] = json.dumps(controls)
    CORE.replace_namespaced_config_map(cm.metadata.name, NAMESPACE, cm)
    gpu = _get_job(_stage_name(identifier, "gpu", controls))
    if gpu and _job_state(gpu.metadata.name)["state"] == "running":
        BATCH.patch_namespaced_job(
            gpu.metadata.name,
            NAMESPACE,
            {"spec": {"suspend": controls["paused"], "parallelism": controls["parallelism"]}},
        )
    return controls


def _stage_name(identifier: str, stage: str, controls: dict) -> str:
    return f"semantic-{stage}-{identifier}-a{controls['attempts'][stage]}"


def _durable_stage_state(identifier: str, stage: str, controls: dict) -> dict:
    """Keep terminal attempts durable after Kubernetes expires their Jobs."""
    attempt = controls["attempts"][stage]
    if controls.get("completed", {}).get(stage) == attempt:
        return {"state": "complete"}
    failure = controls.get("failed", {}).get(stage, {})
    if failure.get("attempt") == attempt:
        return failure["job"]
    job = _job_state(_stage_name(identifier, stage, controls))
    if job["state"] not in ("complete", "failed"):
        return job
    cm = CORE.read_namespaced_config_map(f"semantic-run-{identifier}", NAMESPACE)
    current = json.loads(cm.data["controls.json"])
    if current["attempts"][stage] != attempt:
        return {"state": "queued"}
    if job["state"] == "complete":
        current.setdefault("completed", {})[stage] = attempt
    else:
        current.setdefault("failed", {})[stage] = {"attempt": attempt, "job": job}
    cm.data["controls.json"] = json.dumps(current)
    CORE.replace_namespaced_config_map(cm.metadata.name, NAMESPACE, cm)
    return job


def status(identifier: str) -> dict:
    spec, controls, _ = load_run(identifier)
    stages = {
        name: _job_state(_stage_name(identifier, name, controls))
        for name in controls["attempts"]
    }
    result = result_manifest(identifier)
    prepared = run_manifest(identifier)
    ready = (
        result is not None
        and result.get("status") == "ready_for_review"
        and len(result.get("tasks", [])) == len(spec["streams"])
    )
    for name, stage in stages.items():
        failure = controls.get("failed", {}).get(name, {})
        if ready or controls.get("completed", {}).get(name) == controls["attempts"][name]:
            stage.update(
                state="complete",
                succeeded=stage.get("completions", 1),
                completions=stage.get("completions", 1),
            )
        elif failure.get("attempt") == controls["attempts"][name]:
            stage.update(failure["job"])
    if prepared is not None and stages["prepare"]["state"] == "queued":
        stages["prepare"].update(state="complete", succeeded=1, completions=1)
    if stages["prepare"]["state"] == "complete" and prepared is None:
        stages["prepare"]["state"] = "failed"
    if stages["import"]["state"] == "complete" and (
        result is None or len(result.get("tasks", [])) < len(spec["streams"])
    ):
        stages["import"]["state"] = "failed"
    if ready:
        state = "ready_for_review"
    elif any(item["state"] == "failed" for item in stages.values()):
        state = "failed"
    elif controls["paused"] and stages["gpu"]["state"] in ("queued", "running"):
        state = "paused"
    else:
        state = next(
            (
                label
                for stage, label in (
                    ("import", "importing"),
                    ("dirt", "deriving_dirt"),
                    ("gpu", "running"),
                    ("prepare", "preparing"),
                )
                if stages[stage]["state"] == "running"
            ),
            "queued",
        )
    return {
        "id": identifier,
        "state": state,
        "source": spec["source"],
        "streams": spec["streams"],
        "profile": spec["profile"],
        "controls": controls,
        "stages": stages,
        "result": result,
    }


def reconcile(identifier: str) -> None:
    spec, controls, _ = load_run(identifier)
    result = result_manifest(identifier)
    if (
        result is not None
        and result.get("status") == "ready_for_review"
        and len(result.get("tasks", [])) == len(spec["streams"])
    ):
        return
    manifest = run_manifest(identifier)
    env = [_env("RUN_SPEC_JSON", json.dumps(spec))]
    if manifest is None:
        if _durable_stage_state(identifier, "prepare", controls)["state"] in (
            "complete",
            "failed",
        ):
            return
        _create_job(
            _plain_job(
                _stage_name(identifier, "prepare", controls),
                ["python", "-m", "yolo.semantic_launcher.media"],
                [*env, _env("MEDIA_ACTION", "prepare")],
                scratch=True,
                image=spec["launcher_image"],
            )
        )
        return
    if len(manifest["streams"]) != len(spec["streams"]):
        raise ValueError("prepared stream count differs from selected streams")
    counts = [len(stream["segments"]) for stream in manifest["streams"]]
    if any(count < 1 for count in counts):
        raise ValueError("prepared run has an empty stream")
    spec = {**spec, "segment_counts": counts}
    gpu_name = _stage_name(identifier, "gpu", controls)
    gpu_state = _durable_stage_state(identifier, "gpu", controls)["state"]
    if gpu_state != "complete":
        if gpu_state != "failed" and not controls["paused"]:
            _create_job(_gpu_job(gpu_name, spec, shards(counts), controls["parallelism"]))
        return
    dirt_name = _stage_name(identifier, "dirt", controls)
    dirt_state = _durable_stage_state(identifier, "dirt", controls)["state"]
    if dirt_state != "complete":
        if dirt_state == "failed":
            return
        coords = [
            f"{stream}:{segment}"
            for stream, count in enumerate(counts)
            for segment in range(count)
        ]
        job = _plain_job(
            dirt_name,
            ["python", "-m", "yolo.semantic_launcher.postprocess"],
            [
                *env,
                _env("POSTPROCESS_ACTION", "derive"),
                {
                    "name": "JOB_COMPLETION_INDEX",
                    "valueFrom": {
                        "fieldRef": {
                            "fieldPath": (
                                "metadata.annotations"
                                "['batch.kubernetes.io/job-completion-index']"
                            )
                        }
                    },
                },
                _env("SEGMENT_COORDS_JSON", json.dumps(coords)),
            ],
            indexed=len(coords),
            parallelism=8,
            image=spec["launcher_image"],
        )
        job["spec"]["template"]["spec"]["containers"][0]["command"] = [
            "sh",
            "-ceu",
            """export SEGMENT_COORD=$(python -c 'import json,os
coords=json.loads(os.environ["SEGMENT_COORDS_JSON"])
print(coords[int(os.environ["JOB_COMPLETION_INDEX"])])')
exec python -m yolo.semantic_launcher.postprocess""",
        ]
        _create_job(job)
        return
    if result is None or len(result.get("tasks", [])) < len(spec["streams"]):
        if _durable_stage_state(identifier, "import", controls)["state"] in (
            "complete",
            "failed",
        ):
            return
        _create_job(
            _plain_job(
                _stage_name(identifier, "import", controls),
                ["python", "-m", "yolo.semantic_launcher.postprocess"],
                [*env, _env("POSTPROCESS_ACTION", "import")],
                cvat=True,
                image=spec["launcher_image"],
                profile_config_map=f"semantic-profile-{identifier}",
            )
        )


def reconcile_loop() -> None:
    while True:
        try:
            maps = CORE.list_namespaced_config_map(
                NAMESPACE, label_selector="app.kubernetes.io/name=semantic-launcher"
            )
            for cm in maps.items:
                if cm.metadata.name.startswith("semantic-run-"):
                    try:
                        reconcile(cm.metadata.name.removeprefix("semantic-run-"))
                    except Exception as exc:
                        print(f"reconcile {cm.metadata.name}: {exc}", flush=True)
        except Exception as exc:
            print(f"reconcile listing: {exc}", flush=True)
        time.sleep(20)


def start_reconciler() -> None:
    threading.Thread(target=reconcile_loop, daemon=True).start()
