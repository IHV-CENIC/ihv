"""Render direct-ODM and full-resolution COG Kubernetes Job manifests.

Resource-profile selection and processor-script generation live in their focused modules. This
module owns the Kubernetes metadata, pod wiring, container definitions, and stable Job names.
"""

# ruff: noqa: E501

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping, Sequence
from typing import Any

from map.ingestion.direct_odm_batch_process_scripts import build_process_script
from map.ingestion.direct_odm_batch_profiles import (
    DirectOdmResourceProfile,
    direct_odm_resource_profile,
)

DIRECT_ODM_JOB_NAMESPACE = "ihv-cenic"
DIRECT_ODM_SCRATCH_CLAIM = "map-direct-odm-scratch"
DIRECT_ODM_PROCESS_IMAGE = "docker.io/opendronemap/odm:3.5.6"


def direct_odm_job_name(dataset_id: str) -> str:
    """Return the bounded, deterministic processor Job name for a dataset."""

    return _job_name("map-odm", dataset_id)


def direct_odm_retry_job_name(dataset_id: str, retry_token: str) -> str:
    """Return a distinct, auditable processor Job name for one targeted retry."""

    return _job_name("map-odm-retry", f"{dataset_id}-{retry_token}")


def direct_odm_download_job_name(dataset_id: str) -> str:
    """Return the bounded source-copy Job name for a dataset."""

    return _job_name("map-download", dataset_id)


def fullres_cog_job_name(dataset_id: str) -> str:
    """Return the bounded COG-publication Job name for a dataset."""

    return _job_name("map-cog", dataset_id)


def direct_odm_workspace_upload_job_name(dataset_id: str) -> str:
    """Return the bounded workspace-upload Job name for a dataset."""

    return _job_name("map-upload", dataset_id)


def build_direct_odm_job(entry: Mapping[str, Any], *, batch_id: str) -> dict[str, Any]:
    """Build the processor Job for an approved source set that is already on CephFS.

    Args:
        entry: Approved direct-ODM dataset entry.
        batch_id: Durable ID of the manifest batch that owns the Job.

    Returns:
        Kubernetes Job manifest with the selected processor resource profile.
    """

    dataset_id = str(entry["dataset_id"])
    job_id = f"odm-{_slug(dataset_id)}"
    profile = direct_odm_resource_profile(entry)
    labels = _profile_labels(batch_id, dataset_id, "direct-odm", profile)
    return _job_manifest(
        name=direct_odm_job_name(dataset_id),
        labels=labels,
        active_deadline_seconds=43200,
        containers=[
            _process_container(
                job_id,
                f"/workspace/{job_id}",
                _odm_options(str(entry["asset_class"])),
                profile,
                entry,
            )
        ],
        volumes=[_scratch_workspace_volume()],
    )


def build_direct_odm_download_job(
    entry: Mapping[str, Any], *, batch_id: str
) -> dict[str, Any]:
    """Build the low-resource source-copy Job that precedes processor scheduling.

    Args:
        entry: Approved direct-ODM dataset entry.
        batch_id: Durable ID of the manifest batch that owns the Job.

    Returns:
        Kubernetes Job manifest that copies supported source imagery to the shared workspace.
    """

    dataset_id = str(entry["dataset_id"])
    job_id = f"odm-{_slug(dataset_id)}"
    profile = direct_odm_resource_profile(entry)
    return _job_manifest(
        name=direct_odm_download_job_name(dataset_id),
        labels=_profile_labels(batch_id, dataset_id, "source-download", profile),
        active_deadline_seconds=43200,
        containers=[
            _download_container(
                str(entry["set_prefix"]).strip("/"),
                f"/workspace/{job_id}",
                profile,
            )
        ],
        volumes=[_scratch_workspace_volume(), {"name": "rclone-config", "emptyDir": {}}],
    )


def build_direct_odm_workspace_upload_job(
    entry: Mapping[str, Any], *, batch_id: str
) -> dict[str, Any]:
    """Build the Job that publishes and removes one completed CephFS workspace.

    Args:
        entry: Approved direct-ODM dataset entry.
        batch_id: Durable ID of the manifest batch that owns the Job.

    Returns:
        Kubernetes Job manifest for workspace publication and cleanup.
    """

    dataset_id = str(entry["dataset_id"])
    job_id = f"odm-{_slug(dataset_id)}"
    return _job_manifest(
        name=direct_odm_workspace_upload_job_name(dataset_id),
        labels=_labels(batch_id, dataset_id, "workspace-upload"),
        active_deadline_seconds=43200,
        containers=[
            _workspace_upload_container(
                str(entry["set_prefix"]).strip("/"),
                f"/workspace/{job_id}",
            )
        ],
        volumes=[_scratch_workspace_volume(), {"name": "rclone-config", "emptyDir": {}}],
    )


def build_fullres_cog_job(
    entry: Mapping[str, Any], product: Mapping[str, Any], *, batch_id: str
) -> dict[str, Any]:
    """Build the COG-publication Job for one completed direct-ODM workspace.

    Args:
        entry: Approved direct-ODM dataset entry.
        product: Planned product record containing source and public destination S3 URIs.
        batch_id: Durable ID of the manifest batch that owns the Job.

    Returns:
        Kubernetes Job manifest that converts and publishes a verified full-resolution COG.
    """

    dataset_id = str(entry["dataset_id"])
    return _job_manifest(
        name=fullres_cog_job_name(dataset_id),
        labels=_labels(batch_id, dataset_id, "fullres-cog"),
        active_deadline_seconds=7200,
        init_containers=[
            _cog_download_container(str(product["odm_orthophoto_uri"])),
            _cog_container(),
        ],
        containers=[_cog_upload_container(str(product["storage_uri"]))],
        volumes=[
            {"name": "work", "emptyDir": {}},
            {"name": "rclone-config", "emptyDir": {}},
        ],
        linux_node_selector=False,
    )


def _job_manifest(
    *,
    name: str,
    labels: Mapping[str, str],
    active_deadline_seconds: int,
    containers: Sequence[Mapping[str, Any]],
    volumes: Sequence[Mapping[str, Any]],
    init_containers: Sequence[Mapping[str, Any]] = (),
    linux_node_selector: bool = True,
) -> dict[str, Any]:
    """Build the shared Kubernetes Job envelope while retaining stage-specific pod content."""

    pod_spec: dict[str, Any] = {"restartPolicy": "Never"}
    if linux_node_selector:
        pod_spec["nodeSelector"] = {"kubernetes.io/os": "linux"}
    if init_containers:
        pod_spec["initContainers"] = list(init_containers)
    pod_spec["containers"] = list(containers)
    pod_spec["volumes"] = list(volumes)
    return {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": name,
            "namespace": DIRECT_ODM_JOB_NAMESPACE,
            "labels": dict(labels),
        },
        "spec": {
            "backoffLimit": 0,
            "activeDeadlineSeconds": active_deadline_seconds,
            "ttlSecondsAfterFinished": 604800,
            "template": {"metadata": {"labels": dict(labels)}, "spec": pod_spec},
        },
    }


def _download_container(
    source_prefix: str,
    workdir: str,
    profile: DirectOdmResourceProfile,
) -> dict[str, Any]:
    """Return the low-resource rclone container for source imagery."""

    return {
        "name": "download",
        "image": "docker.io/rclone/rclone:1",
        "command": ["/bin/sh", "-c"],
        "args": [
            _rclone_config_script()
            + f"rm -rf '{workdir}'\n"
            + f"mkdir -p '{workdir}/images'\n"
            + f"rclone copy 's3:ihv-cenic/{source_prefix}/' '{workdir}/images' \\\n  --config /config/rclone/rclone.conf \\\n  --filter '- derivatives/**' \\\n  --filter '- output/**' \\\n  --filter '- **/output/**' \\\n  --filter '+ *.jpg' \\\n  --filter '+ *.jpeg' \\\n  --filter '+ *.JPG' \\\n  --filter '+ *.JPEG' \\\n  --filter '+ *.tiff' \\\n  --filter '+ *.tif' \\\n  --filter '+ *.TIFF' \\\n  --filter '+ *.TIF' \\\n  --filter '- *'\n"
            + f"test -n \"$(find '{workdir}/images' -type f -print -quit)\"\n"
        ],
        "envFrom": [{"secretRef": {"name": "scaleodm-secrets"}}],
        "resources": _resources(
            cpu=profile.download_cpu,
            memory=profile.download_memory,
            ephemeral_request=profile.download_ephemeral_request,
            ephemeral_limit=profile.download_ephemeral_limit,
        ),
        "volumeMounts": _mounts("workspace", "/workspace")
        + _mounts("rclone-config", "/config/rclone"),
    }


def _process_container(
    job_id: str,
    workdir: str,
    odm_options: str,
    profile: DirectOdmResourceProfile,
    entry: Mapping[str, Any],
) -> dict[str, Any]:
    """Return the CPU-only ODM processor container for one approved entry."""

    return {
        "name": "process",
        "image": DIRECT_ODM_PROCESS_IMAGE,
        "command": ["/bin/bash", "-c"],
        "args": [
            build_process_script(
                entry,
                job_id=job_id,
                workdir=workdir,
                odm_options=odm_options,
                profile=profile,
            )
        ],
        "env": [
            {"name": "MAP_SCALEODM_ORTHOPHOTO_RESOLUTION", "value": "0.1"},
            {"name": "MAP_ODM_GDAL_CACHE_MAX_MIB", "value": profile.gdal_cache_max_mib},
        ],
        "envFrom": [{"secretRef": {"name": "scaleodm-secrets"}}],
        "resources": _resources(
            cpu=profile.cpu,
            memory=profile.memory,
            ephemeral_request=profile.ephemeral_request,
            ephemeral_limit=profile.ephemeral_limit,
        ),
        "volumeMounts": _mounts("workspace", "/workspace"),
    }


def _workspace_upload_container(source_prefix: str, workdir: str) -> dict[str, Any]:
    """Return the rclone container that publishes then removes the completed workspace."""

    return {
        "name": "upload",
        "image": "docker.io/rclone/rclone:1",
        "command": ["/bin/sh", "-c"],
        "args": [
            _rclone_config_script()
            + f"test -d '{workdir}'\n"
            + f"rm -rf '{workdir}/images'\n"
            + f"rclone copy '{workdir}' 's3:ihv-cenic/{source_prefix}/derivatives/odm/' \\\n  --config /config/rclone/rclone.conf \\\n  --exclude 'images/**'\n"
            + f"rm -rf '{workdir}'\n"
        ],
        "envFrom": [{"secretRef": {"name": "scaleodm-secrets"}}],
        "resources": _resources(
            cpu="1", memory="2Gi", ephemeral_request="2Gi", ephemeral_limit="10Gi"
        ),
        "volumeMounts": _mounts("workspace", "/workspace")
        + _mounts("rclone-config", "/config/rclone"),
    }


def _cog_download_container(source_uri: str) -> dict[str, Any]:
    """Return the COG source-download init container."""

    return {
        "name": "download",
        "image": "docker.io/rclone/rclone:1",
        "command": ["/bin/sh", "-c"],
        "args": [
            _rclone_config_script()
            + f"rclone copyto '{_rclone_uri(source_uri)}' /work/input/odm_orthophoto.tif \\\n  --config /config/rclone/rclone.conf\n"
            + "test -s /work/input/odm_orthophoto.tif\n"
        ],
        "envFrom": [{"secretRef": {"name": "scaleodm-secrets"}}],
        "resources": _resources(
            cpu="2", memory="8Gi", ephemeral_request="100Gi", ephemeral_limit="300Gi"
        ),
        "volumeMounts": _mounts("work", "/work") + _mounts("rclone-config", "/config/rclone"),
    }


def _cog_container() -> dict[str, Any]:
    """Return the in-Pod COG converter, kept as an init stage for fail-fast semantics."""

    return {
        "name": "cog",
        "image": DIRECT_ODM_PROCESS_IMAGE,
        "command": ["/bin/bash", "-c"],
        "args": [
            "set -euo pipefail\n"
            "gdal_translate -of COG -co COMPRESS=DEFLATE -co PREDICTOR=2 -co BIGTIFF=IF_SAFER \\\n  -co BLOCKSIZE=512 -co NUM_THREADS=8 -co RESAMPLING=AVERAGE \\\n  /work/input/odm_orthophoto.tif /work/odm_orthophoto.cog.tif\n"
            "python3 - <<'PY'\n"
            "import json, subprocess\n"
            "source = json.loads(subprocess.check_output(['gdalinfo', '-json', '/work/input/odm_orthophoto.tif']))\n"
            "cog = json.loads(subprocess.check_output(['gdalinfo', '-json', '/work/odm_orthophoto.cog.tif']))\n"
            "if source.get('size') != cog.get('size'): raise SystemExit('COG size changed')\n"
            "if len(source.get('bands', [])) != len(cog.get('bands', [])): raise SystemExit('COG band count changed')\n"
            "print(json.dumps({'source_size': source.get('size'), 'cog_size': cog.get('size'), 'bands': len(cog.get('bands', []))}))\n"
            "PY\n"
        ],
        "env": [{"name": "GDAL_CACHEMAX", "value": "8192"}],
        "resources": _resources(
            cpu="16", memory="64Gi", ephemeral_request="300Gi", ephemeral_limit="400Gi"
        ),
        "volumeMounts": _mounts("work", "/work"),
    }


def _cog_upload_container(destination_uri: str) -> dict[str, Any]:
    """Return the COG-publication container that verifies its uploaded object exists."""

    return {
        "name": "upload",
        "image": "docker.io/rclone/rclone:1",
        "command": ["/bin/sh", "-c"],
        "args": [
            "set -eu\n"
            f"rclone copyto /work/odm_orthophoto.cog.tif '{_rclone_uri(destination_uri)}' \\\n  --config /config/rclone/rclone.conf\n"
            f"rclone lsl '{_rclone_uri(destination_uri)}' --config /config/rclone/rclone.conf\n"
        ],
        "envFrom": [{"secretRef": {"name": "scaleodm-secrets"}}],
        "resources": _resources(
            cpu="1", memory="2Gi", ephemeral_request="2Gi", ephemeral_limit="10Gi"
        ),
        "volumeMounts": _mounts("work", "/work") + _mounts("rclone-config", "/config/rclone"),
    }


def _rclone_config_script() -> str:
    """Return the shared rclone configuration bootstrap for S3-backed containers."""

    return (
        "set -eu\nmkdir -p /config/rclone\ncat > /config/rclone/rclone.conf <<EOF\n"
        "[s3]\ntype = s3\nprovider = Other\nenv_auth = true\n"
        "region = ${AWS_DEFAULT_REGION:-us-east-1}\nendpoint = ${AWS_S3_ENDPOINT}\n"
        "force_path_style = true\nEOF\n"
    )


def _resources(
    *, cpu: str, memory: str, ephemeral_request: str, ephemeral_limit: str
) -> dict[str, dict[str, str]]:
    """Return matching CPU, memory, and scratch-storage requests and limits."""

    requests = {"cpu": cpu, "memory": memory, "ephemeral-storage": ephemeral_request}
    limits = {"cpu": cpu, "memory": memory, "ephemeral-storage": ephemeral_limit}
    return {"requests": requests, "limits": limits}


def _scratch_workspace_volume() -> dict[str, Any]:
    """Return the shared CephFS workspace volume definition."""

    return {
        "name": "workspace",
        "persistentVolumeClaim": {"claimName": DIRECT_ODM_SCRATCH_CLAIM},
    }


def _mounts(name: str, path: str) -> list[dict[str, str]]:
    """Return one named volume mount."""

    return [{"name": name, "mountPath": path}]


def _profile_labels(
    batch_id: str,
    dataset_id: str,
    stage: str,
    profile: DirectOdmResourceProfile,
) -> dict[str, str]:
    """Add the selected resource-profile label to the standard Job labels."""

    labels = _labels(batch_id, dataset_id, stage)
    labels["ihv.cenic/resource-profile"] = profile.name
    return labels


def _labels(batch_id: str, dataset_id: str, stage: str) -> dict[str, str]:
    """Return the stable labels used to identify one Job stage."""

    return {
        "app.kubernetes.io/name": "map-direct-odm-batch",
        "ihv.cenic/batch": _slug(batch_id)[:63],
        "ihv.cenic/dataset": _slug(dataset_id)[:63],
        "ihv.cenic/stage": stage,
    }


def _job_name(prefix: str, dataset_id: str) -> str:
    """Build a bounded Kubernetes name that remains distinct after slug truncation."""

    slug = _slug(dataset_id)
    digest = hashlib.sha1(dataset_id.encode("utf-8")).hexdigest()[:8]
    return f"{prefix}-{slug[: 53 - len(prefix)]}-{digest}".rstrip("-")


def _slug(value: str) -> str:
    """Normalize a value for use in a Kubernetes label or Job name."""

    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def _odm_options(asset_class: str) -> str:
    """Return source-class-specific ODM command options."""

    if asset_class == "drone_multispectral":
        return "--radiometric-calibration camera"
    if asset_class == "drone_rgb_image":
        return "--fast-orthophoto"
    raise ValueError(f"unsupported direct ODM asset class: {asset_class}")


def _rclone_uri(uri: str) -> str:
    """Convert a validated ihv-cenic S3 URI to rclone's remote-path form."""

    if not uri.startswith("s3://ihv-cenic/"):
        raise ValueError(f"expected ihv-cenic S3 URI, got {uri}")
    return "s3:ihv-cenic/" + uri.removeprefix("s3://ihv-cenic/")


__all__ = [
    "DIRECT_ODM_JOB_NAMESPACE",
    "DIRECT_ODM_SCRATCH_CLAIM",
    "build_direct_odm_download_job",
    "build_direct_odm_job",
    "build_direct_odm_workspace_upload_job",
    "build_fullres_cog_job",
    "direct_odm_download_job_name",
    "direct_odm_job_name",
    "direct_odm_workspace_upload_job_name",
    "fullres_cog_job_name",
]
