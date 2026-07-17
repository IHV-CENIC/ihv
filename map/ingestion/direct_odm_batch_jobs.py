"""Render direct ODM and full-resolution COG Kubernetes Jobs for one batch entry."""

# ruff: noqa: E501

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from typing import Any


def direct_odm_job_name(dataset_id: str) -> str:
    """Return a bounded, deterministic direct-ODM Job name."""

    return _job_name("map-odm", dataset_id)


def fullres_cog_job_name(dataset_id: str) -> str:
    """Return a bounded, deterministic full-resolution COG Job name."""

    return _job_name("map-cog", dataset_id)


def build_direct_odm_job(entry: Mapping[str, Any], *, batch_id: str) -> dict[str, Any]:
    """Build one full-resolution direct GPU ODM Job from an approved entry."""

    dataset_id = str(entry["dataset_id"])
    source_prefix = str(entry["set_prefix"]).strip("/")
    job_name = direct_odm_job_name(dataset_id)
    job_id = f"odm-{_slug(dataset_id)}"
    workdir = f"/workspace/{job_id}"
    odm_options = _odm_options(str(entry["asset_class"]))
    labels = _labels(batch_id, dataset_id, "direct-odm")
    return {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {"name": job_name, "namespace": "scaleodm", "labels": labels},
        "spec": {
            "backoffLimit": 0,
            "activeDeadlineSeconds": 43200,
            "ttlSecondsAfterFinished": 604800,
            "template": {
                "metadata": {"labels": labels},
                "spec": {
                    "restartPolicy": "Never",
                    "nodeSelector": {
                        "feature.node.kubernetes.io/pci-10de.present": "true",
                        "kubernetes.io/os": "linux",
                    },
                    "tolerations": [
                        {"key": "nvidia.com/gpu", "operator": "Exists", "effect": "NoSchedule"}
                    ],
                    "initContainers": [
                        _download_container(source_prefix, workdir),
                    ],
                    "containers": [
                        _process_container(job_id, workdir, odm_options),
                        _workspace_upload_container(source_prefix, workdir),
                    ],
                    "volumes": [
                        {"name": "workspace", "emptyDir": {}},
                        {"name": "rclone-config", "emptyDir": {}},
                    ],
                },
            },
        },
    }


def build_fullres_cog_job(
    entry: Mapping[str, Any], product: Mapping[str, Any], *, batch_id: str
) -> dict[str, Any]:
    """Build a COG publication Job for a completed direct ODM workspace."""

    dataset_id = str(entry["dataset_id"])
    source_uri = str(product["odm_orthophoto_uri"])
    destination_uri = str(product["storage_uri"])
    labels = _labels(batch_id, dataset_id, "fullres-cog")
    return {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": fullres_cog_job_name(dataset_id),
            "namespace": "scaleodm",
            "labels": labels,
        },
        "spec": {
            "backoffLimit": 0,
            "activeDeadlineSeconds": 7200,
            "ttlSecondsAfterFinished": 604800,
            "template": {
                "metadata": {"labels": labels},
                "spec": {
                    "restartPolicy": "Never",
                    "initContainers": [_cog_download_container(source_uri)],
                    "containers": [
                        _cog_container(),
                        _cog_upload_container(destination_uri),
                    ],
                    "volumes": [
                        {"name": "work", "emptyDir": {}},
                        {"name": "rclone-config", "emptyDir": {}},
                    ],
                },
            },
        },
    }


def _download_container(source_prefix: str, workdir: str) -> dict[str, Any]:
    return {
        "name": "download",
        "image": "docker.io/rclone/rclone:1",
        "command": ["/bin/sh", "-c"],
        "args": [
            _rclone_config_script()
            + f"mkdir -p '{workdir}/images'\n"
            + f"rclone copy 's3:ihv-cenic/{source_prefix}/' '{workdir}/images' \\\n+  --config /config/rclone/rclone.conf \\\n+  --filter '- derivatives/**' \\\n+  --filter '- output/**' \\\n+  --filter '- **/output/**' \\\n+  --filter '+ *.jpg' \\\n+  --filter '+ *.jpeg' \\\n+  --filter '+ *.JPG' \\\n+  --filter '+ *.JPEG' \\\n+  --filter '+ *.tiff' \\\n+  --filter '+ *.tif' \\\n+  --filter '+ *.TIFF' \\\n+  --filter '+ *.TIF' \\\n+  --filter '- *'\n"
            + f"test -n \"$(find '{workdir}/images' -type f -print -quit)\"\n"
        ],
        "envFrom": [{"secretRef": {"name": "scaleodm-secrets"}}],
        "resources": _resources(cpu="2", memory="8Gi", ephemeral_request="20Gi", ephemeral_limit="100Gi"),
        "volumeMounts": _mounts("workspace", "/workspace") + _mounts("rclone-config", "/config/rclone"),
    }


def _process_container(job_id: str, workdir: str, odm_options: str) -> dict[str, Any]:
    return {
        "name": "process",
        "image": "docker.io/opendronemap/odm:gpu",
        "command": ["/bin/bash", "-c"],
        "args": [
            "set -euo pipefail\n"
            + "status_file='/workspace/.process-status'\n"
            + "finish() { rc=$?; trap - EXIT; printf '%s\\n' \"$rc\" > \"$status_file\"; exit \"$rc\"; }\n"
            + "trap finish EXIT\n"
            + "python3 - <<'PY'\n"
            + "from pathlib import Path\n"
            + "path = Path('/code/venv/lib/python3.12/site-packages/exifread/core/exif_header.py')\n"
            + "source = path.read_text()\n"
            + "old = 'printable = str(values[0])'\n"
            + "new = 'printable = str(values[0]) if values else \"\"'\n"
            + "if old in source: path.write_text(source.replace(old, new, 1))\n"
            + "elif new not in source: raise SystemExit('expected exifread expression not found')\n"
            + "PY\n"
            + f"python3 run.py {odm_options} --feature-type sift --max-concurrency 4 \\\n+  --orthophoto-resolution \"${{MAP_SCALEODM_ORTHOPHOTO_RESOLUTION:-0.1}}\" \\\n+  --project-path /workspace '{job_id}'\n"
        ],
        "env": [
            {"name": "MAP_SCALEODM_ORTHOPHOTO_RESOLUTION", "value": "0.1"},
            {"name": "NVIDIA_DRIVER_CAPABILITIES", "value": "compute,utility"},
        ],
        "envFrom": [{"secretRef": {"name": "scaleodm-secrets"}}],
        "resources": _resources(
            cpu="32", memory="160Gi", ephemeral_request="100Gi", ephemeral_limit="300Gi", gpu="1"
        ),
        "volumeMounts": _mounts("workspace", "/workspace"),
    }


def _workspace_upload_container(source_prefix: str, workdir: str) -> dict[str, Any]:
    return {
        "name": "upload",
        "image": "docker.io/rclone/rclone:1",
        "command": ["/bin/sh", "-c"],
        "args": [
            "set -eu\n"
            + "while [ ! -f /workspace/.process-status ]; do sleep 10; done\n"
            + "test \"$(cat /workspace/.process-status)\" = 0\n"
            + f"rm -rf '{workdir}/images'\n"
            + f"rclone copy '{workdir}' 's3:ihv-cenic/{source_prefix}/derivatives/odm/' \\\n+  --config /config/rclone/rclone.conf \\\n+  --exclude 'images/**' --exclude '.process-status'\n"
        ],
        "envFrom": [{"secretRef": {"name": "scaleodm-secrets"}}],
        "resources": _resources(cpu="1", memory="2Gi", ephemeral_request="2Gi", ephemeral_limit="10Gi"),
        "volumeMounts": _mounts("workspace", "/workspace") + _mounts("rclone-config", "/config/rclone"),
    }


def _cog_download_container(source_uri: str) -> dict[str, Any]:
    return {
        "name": "download",
        "image": "docker.io/rclone/rclone:1",
        "command": ["/bin/sh", "-c"],
        "args": [
            _rclone_config_script()
            + f"rclone copyto '{_rclone_uri(source_uri)}' /work/input/odm_orthophoto.tif \\\n+  --config /config/rclone/rclone.conf\n"
            + "test -s /work/input/odm_orthophoto.tif\n"
        ],
        "envFrom": [{"secretRef": {"name": "scaleodm-secrets"}}],
        "resources": _resources(cpu="2", memory="8Gi", ephemeral_request="100Gi", ephemeral_limit="300Gi"),
        "volumeMounts": _mounts("work", "/work") + _mounts("rclone-config", "/config/rclone"),
    }


def _cog_container() -> dict[str, Any]:
    return {
        "name": "cog",
        "image": "docker.io/opendronemap/odm:3.5.6",
        "command": ["/bin/bash", "-c"],
        "args": [
            "set -euo pipefail\n"
            "status_file=/work/.cog-status\n"
            "finish() { rc=$?; trap - EXIT; printf '%s\\n' \"$rc\" > \"$status_file\"; exit \"$rc\"; }\n"
            "trap finish EXIT\n"
            "gdal_translate -of COG -co COMPRESS=DEFLATE -co PREDICTOR=2 -co BIGTIFF=IF_SAFER \\\n+  -co BLOCKSIZE=512 -co NUM_THREADS=ALL_CPUS -co RESAMPLING=AVERAGE \\\n+  /work/input/odm_orthophoto.tif /work/odm_orthophoto.cog.tif\n"
            "python3 - <<'PY'\n"
            "import json, subprocess\n"
            "source = json.loads(subprocess.check_output(['gdalinfo', '-json', '/work/input/odm_orthophoto.tif']))\n"
            "cog = json.loads(subprocess.check_output(['gdalinfo', '-json', '/work/odm_orthophoto.cog.tif']))\n"
            "if source.get('size') != cog.get('size'): raise SystemExit('COG size changed')\n"
            "if len(source.get('bands', [])) != len(cog.get('bands', [])): raise SystemExit('COG band count changed')\n"
            "print(json.dumps({'source_size': source.get('size'), 'cog_size': cog.get('size'), 'bands': len(cog.get('bands', []))}))\n"
            "PY\n"
        ],
        "resources": _resources(cpu="16", memory="32Gi", ephemeral_request="300Gi", ephemeral_limit="400Gi"),
        "volumeMounts": _mounts("work", "/work"),
    }


def _cog_upload_container(destination_uri: str) -> dict[str, Any]:
    return {
        "name": "upload",
        "image": "docker.io/rclone/rclone:1",
        "command": ["/bin/sh", "-c"],
        "args": [
            "set -eu\n"
            "while [ ! -f /work/.cog-status ]; do sleep 5; done\n"
            "test \"$(cat /work/.cog-status)\" = 0\n"
            f"rclone copyto /work/odm_orthophoto.cog.tif '{_rclone_uri(destination_uri)}' \\\n+  --config /config/rclone/rclone.conf\n"
            f"rclone lsl '{_rclone_uri(destination_uri)}' --config /config/rclone/rclone.conf\n"
        ],
        "envFrom": [{"secretRef": {"name": "scaleodm-secrets"}}],
        "resources": _resources(cpu="1", memory="2Gi", ephemeral_request="2Gi", ephemeral_limit="10Gi"),
        "volumeMounts": _mounts("work", "/work") + _mounts("rclone-config", "/config/rclone"),
    }


def _rclone_config_script() -> str:
    return (
        "set -eu\nmkdir -p /config/rclone\ncat > /config/rclone/rclone.conf <<EOF\n"
        "[s3]\ntype = s3\nprovider = Other\nenv_auth = true\n"
        "region = ${AWS_DEFAULT_REGION:-us-east-1}\nendpoint = ${AWS_S3_ENDPOINT}\n"
        "force_path_style = true\nEOF\n"
    )


def _resources(*, cpu: str, memory: str, ephemeral_request: str, ephemeral_limit: str, gpu: str | None = None) -> dict[str, dict[str, str]]:
    requests = {"cpu": cpu, "memory": memory, "ephemeral-storage": ephemeral_request}
    limits = {"cpu": cpu, "memory": memory, "ephemeral-storage": ephemeral_limit}
    if gpu:
        limits["nvidia.com/gpu"] = gpu
    return {"requests": requests, "limits": limits}


def _mounts(name: str, path: str) -> list[dict[str, str]]:
    return [{"name": name, "mountPath": path}]


def _labels(batch_id: str, dataset_id: str, stage: str) -> dict[str, str]:
    return {
        "app.kubernetes.io/name": "map-direct-odm-batch",
        "ihv.cenic/batch": _slug(batch_id)[:63],
        "ihv.cenic/dataset": _slug(dataset_id)[:63],
        "ihv.cenic/stage": stage,
    }


def _job_name(prefix: str, dataset_id: str) -> str:
    slug = _slug(dataset_id)
    digest = hashlib.sha1(dataset_id.encode("utf-8")).hexdigest()[:8]
    return f"{prefix}-{slug[:53 - len(prefix)]}-{digest}".rstrip("-")


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def _odm_options(asset_class: str) -> str:
    if asset_class == "drone_multispectral":
        return "--radiometric-calibration camera"
    if asset_class == "drone_rgb_image":
        return "--fast-orthophoto"
    raise ValueError(f"unsupported direct ODM asset class: {asset_class}")


def _rclone_uri(uri: str) -> str:
    if not uri.startswith("s3://ihv-cenic/"):
        raise ValueError(f"expected ihv-cenic S3 URI, got {uri}")
    return "s3:ihv-cenic/" + uri.removeprefix("s3://ihv-cenic/")


__all__ = [
    "build_direct_odm_job",
    "build_fullres_cog_job",
    "direct_odm_job_name",
    "fullres_cog_job_name",
]
