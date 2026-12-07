"""Build semantic launcher Jobs without Kubernetes or S3 client operations.

The controller supplies run specifications and stage names. This module owns
container commands, resource requests, mounts, credentials, and indexed work.
Environment settings select the namespace and the current launcher image.
"""

from __future__ import annotations

import json
import os
import re

from yolo.semantic_launcher.contracts import output_prefix, shards

NAMESPACE = os.environ.get("POD_NAMESPACE", "ihv-cenic")
IMAGE = os.environ["SEMANTIC_LAUNCHER_IMAGE"]
IMAGE_WORKER_SOURCE = "launcher-image"
IMAGE_WORKER_PATH = "/app/semantic-worker/worker.py"
GPU_IMAGE = (
    "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/sam3-jupyterhub"
    "@sha256:28c38cc185b4436a6a427be5f861ef225ce923de87c18e6b6c42325b7db8e1c7"
)
RUNTIME_KEY = "_cvat/tests/sam3/semantic-i360-p-20260724/runtime/sam3-runtime-2345a4ad.tar.gz"
MODEL_KEY = "_cvat/models/sam3/sam3.pt"


def _env(name: str, value: str) -> dict:
    """Build one literal container environment entry."""
    return {"name": name, "value": value}


def _secret_env():
    """Select the S3 credential Secret for a container."""
    return [{"secretRef": {"name": "s3-credentials"}}]


def _resources(cpu: str, memory: str, ephemeral: str, *, gpu: bool = False):
    """Use equal requests and limits, with one GPU when requested."""
    values = {"cpu": cpu, "memory": memory, "ephemeral-storage": ephemeral}
    if gpu:
        values["nvidia.com/gpu"] = "1"
    return {"requests": values, "limits": values}


def require_pinned_launcher(image: str) -> None:
    """Require the same immutable launcher image for every retry of its worker."""
    if not re.fullmatch(r"[^@\s]+@sha256:[0-9a-f]{64}", image):
        raise ValueError("Image-owned workers require a digest-pinned launcher image")


def _worker_installer(spec: dict) -> dict:
    """Check and copy the run's worker before any GPU code runs."""
    image = spec["launcher_image"]
    require_pinned_launcher(image)
    digest = spec.get("profile_hashes", {}).get("worker.py", "")
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("Image-owned workers require a valid worker checksum")
    return {
        "name": "install-image-worker",
        "image": image,
        "imagePullPolicy": "IfNotPresent",
        "command": ["sh", "-ec"],
        "args": [
            'printf "%s  %s\\n" "$WORKER_SHA256" "$1" | sha256sum -c -\n'
            'cp "$1" /image-worker/worker.py',
            "install-image-worker",
            IMAGE_WORKER_PATH,
        ],
        "env": [_env("WORKER_SHA256", digest)],
        "resources": _resources("50m", "64Mi", "16Mi"),
        "securityContext": {
            "runAsNonRoot": True,
            "runAsUser": 65532,
            "runAsGroup": 65532,
            "allowPrivilegeEscalation": False,
            "readOnlyRootFilesystem": True,
            "capabilities": {"drop": ["ALL"]},
            "seccompProfile": {"type": "RuntimeDefault"},
        },
        "volumeMounts": [{"name": "image-worker", "mountPath": "/image-worker"}],
    }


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
    """Build a CPU Job with caller-selected mounts and completion policy.

    Args:
        name: Kubernetes Job name, including the attempt when applicable.
        command: Container command, retained in caller order.
        env: Stage environment entries, appended after the AWS metadata setting.
        scratch: Mount the shared scratch claim and use preparation resources.
        cvat: Add CVAT credentials and the read-only profile mount.
        indexed: Completion count, or None for a non-indexed Job.
        parallelism: Concurrent workers for an indexed Job.
        image: Current or run-pinned launcher image.
        profile_config_map: Profile containing CVAT labels.

    Returns:
        A fresh manifest with a two-retry limit and seven-day finished Job TTL.
    """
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


def gpu_job(name: str, spec: dict, parallelism: int) -> dict:
    """Build indexed GPU work from the prepared stream segment counts.

    Args:
        name: Attempt-specific Kubernetes Job name.
        spec: Run identity, segment counts, pinned GPU image, and input ETags.
        parallelism: Requested concurrent GPU workers.

    Returns:
        A fresh A10 Job with ordered shards, equal resource requests and limits,
        runtime/model ETag checks, and the immutable run profile mount.

    Raises:
        KeyError: If a required run specification field is absent.
        ValueError: If the run identity or segment counts are invalid.
    """
    segment_shards = shards(spec["segment_counts"])
    prefix = output_prefix(spec["id"])
    source = spec.get("worker_source", "configmap")
    if source not in ("configmap", IMAGE_WORKER_SOURCE):
        raise ValueError("Unknown semantic worker source")
    image_worker = source == IMAGE_WORKER_SOURCE
    worker = "/image-worker/worker.py" if image_worker else "/scripts/worker.py"
    # The SAM3 runtime imports pkg_resources. Setuptools 82.0.0 removed that module, and the
    # December 7 SAM3 image does not include it. Setuptools 81.0.0 is the last release with it.
    script = (
        """set -euo pipefail
mkdir -p /work/runtime
tar -xzf /work/sam3-runtime.tar.gz -C /work/runtime
python -m pip install --no-cache-dir --no-deps /work/runtime
python -m pip install --no-cache-dir --no-deps \
  'timm==1.0.30' 'ftfy==6.1.1' 'iopath==0.1.10' \
  'einops==0.8.2' 'pycocotools==2.0.11' \
  'zstandard==0.25.0' 'portalocker==4.4.0' \
  'setuptools==81.0.0'
read -r STREAM_INDEX SEGMENT_START SEGMENT_END EXPECTED_SEGMENTS < <(
  python -c 'import json,os
x=json.loads(os.environ["SHARDS_JSON"])[int(os.environ["JOB_COMPLETION_INDEX"])]
print(x["stream"],x["start"],x["end"],x["count"])'
)
export STREAM_INDEX SEGMENT_START SEGMENT_END EXPECTED_SEGMENTS
"""
        + f"python {worker}\n"
    )
    # Shard selection uses fixed code. JSON values contain integers only.
    shard_values = [
        {**item, "count": spec["segment_counts"][item["stream"]]} for item in segment_shards
    ]
    worker_mounts = [
        {"name": "work", "mountPath": "/work"},
        {"name": "script", "mountPath": "/scripts", "readOnly": True},
    ]
    volumes = [
        {"name": "work", "emptyDir": {"sizeLimit": "20Gi"}},
        {"name": "script", "configMap": {"name": f"semantic-profile-{spec['id']}"}},
    ]
    pod: dict = {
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
                "volumeMounts": worker_mounts,
            }
        ],
        "volumes": volumes,
    }
    if image_worker:
        pod["initContainers"].insert(0, _worker_installer(spec))
        volumes.append({"name": "image-worker", "emptyDir": {"sizeLimit": "1Mi"}})
        worker_mounts.append(
            {"name": "image-worker", "mountPath": "/image-worker", "readOnly": True}
        )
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


def inspection_job(name: str, identity: dict, identifier: str) -> dict:
    """Build source inspection work with the current launcher image.

    Args:
        name: Kubernetes Job name.
        identity: Source object identity serialized into the worker environment.
        identifier: Inspection identity used for the output manifest.

    Returns:
        A fresh CPU Job with the shared scratch claim.
    """
    return _plain_job(
        name,
        ["python", "-m", "yolo.semantic_launcher.media"],
        [
            _env("MEDIA_ACTION", "inspect"),
            _env("SOURCE_IDENTITY_JSON", json.dumps(identity)),
            _env("INSPECTION_ID", identifier),
        ],
        scratch=True,
    )


def prepare_job(name: str, spec: dict) -> dict:
    """Build media preparation work with the run-pinned launcher image.

    Args:
        name: Attempt-specific Kubernetes Job name.
        spec: Original persisted run specification, serialized without changes.

    Returns:
        A fresh preparation Job with the shared scratch claim.

    Raises:
        KeyError: If the launcher image is absent.
    """
    env = [_env("RUN_SPEC_JSON", json.dumps(spec))]
    return _plain_job(
        name,
        ["python", "-m", "yolo.semantic_launcher.media"],
        [*env, _env("MEDIA_ACTION", "prepare")],
        scratch=True,
        image=spec["launcher_image"],
    )


def dirt_job(name: str, spec: dict, segment_counts: list[int]) -> dict:
    """Build indexed dirt work in stream order, then segment order.

    Args:
        name: Attempt-specific Kubernetes Job name.
        spec: Original persisted run specification, without derived counts.
        segment_counts: Prepared segment count for each selected stream.

    Returns:
        A fresh CPU Job with eight parallel workers and an indexed coordinate
        selector. The run environment retains the original specification.

    Raises:
        KeyError: If the launcher image is absent.
    """
    env = [_env("RUN_SPEC_JSON", json.dumps(spec))]
    coords = [
        f"{stream}:{segment}"
        for stream, count in enumerate(segment_counts)
        for segment in range(count)
    ]
    job = _plain_job(
        name,
        ["python", "-m", "yolo.semantic_launcher.postprocess"],
        [
            *env,
            _env("POSTPROCESS_ACTION", "derive"),
            {
                "name": "JOB_COMPLETION_INDEX",
                "valueFrom": {
                    "fieldRef": {
                        "fieldPath": (
                            "metadata.annotations['batch.kubernetes.io/job-completion-index']"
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
    return job


def import_job(name: str, spec: dict, identifier: str) -> dict:
    """Build CVAT review import work with the immutable run profile.

    Args:
        name: Attempt-specific Kubernetes Job name.
        spec: Original persisted run specification, without derived counts.
        identifier: ConfigMap-selected run identity used for the profile mount.

    Returns:
        A fresh CPU Job with CVAT credentials and the run-specific profile mount.

    Raises:
        KeyError: If the launcher image is absent.
    """
    env = [_env("RUN_SPEC_JSON", json.dumps(spec))]
    return _plain_job(
        name,
        ["python", "-m", "yolo.semantic_launcher.postprocess"],
        [*env, _env("POSTPROCESS_ACTION", "import")],
        cvat=True,
        image=spec["launcher_image"],
        profile_config_map=f"semantic-profile-{identifier}",
    )
