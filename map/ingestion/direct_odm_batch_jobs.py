"""Render direct-ODM workspace Kubernetes Job manifests.

Resource-profile selection and processor-script generation live in their focused modules. This
module owns source transfer, ODM processing, workspace publication, and their stable Job names.
Full-resolution COG conversion and publication live in ``fullres_cog_jobs``.
"""

# ruff: noqa: E501

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from map.ingestion.direct_odm_batch_process_scripts import build_process_script
from map.ingestion.direct_odm_batch_profiles import (
    DirectOdmResourceProfile,
    direct_odm_resource_profile,
)
from map.ingestion.kubernetes_job_support import (
    bounded_kubernetes_job_name,
    build_kubernetes_job_manifest,
    build_rclone_container,
    kubernetes_job_resources,
    kubernetes_slug,
    kubernetes_stage_labels,
    volume_mounts,
)

DIRECT_ODM_JOB_NAMESPACE = "ihv-cenic"
DIRECT_ODM_SCRATCH_CLAIM = "map-direct-odm-scratch"
DIRECT_ODM_PROCESS_IMAGE = "docker.io/opendronemap/odm:3.5.6"


def direct_odm_job_name(dataset_id: str) -> str:
    """Return the bounded, deterministic processor Job name for a dataset."""

    return bounded_kubernetes_job_name("map-odm", dataset_id)


def direct_odm_retry_job_name(dataset_id: str, retry_token: str) -> str:
    """Return a distinct, auditable processor Job name for one targeted retry."""

    return bounded_kubernetes_job_name("map-odm-retry", f"{dataset_id}-{retry_token}")


def direct_odm_download_job_name(dataset_id: str) -> str:
    """Return the bounded source-copy Job name for a dataset."""

    return bounded_kubernetes_job_name("map-download", dataset_id)


def direct_odm_workspace_upload_job_name(dataset_id: str) -> str:
    """Return the bounded workspace-upload Job name for a dataset."""

    return bounded_kubernetes_job_name("map-upload", dataset_id)


def build_direct_odm_job(entry: Mapping[str, Any], *, batch_id: str) -> dict[str, Any]:
    """Build the processor Job for an approved source set that is already on CephFS.

    Args:
        entry: Approved direct-ODM dataset entry.
        batch_id: Durable ID of the manifest batch that owns the Job.

    Returns:
        Kubernetes Job manifest with the selected processor resource profile.
    """

    dataset_id = str(entry["dataset_id"])
    job_id = f"odm-{kubernetes_slug(dataset_id)}"
    profile = direct_odm_resource_profile(entry)
    labels = kubernetes_stage_labels(
        "map-direct-odm-batch",
        batch_id,
        dataset_id,
        "direct-odm",
        resource_profile=profile.name,
    )
    return build_kubernetes_job_manifest(
        name=direct_odm_job_name(dataset_id),
        namespace=DIRECT_ODM_JOB_NAMESPACE,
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
    job_id = f"odm-{kubernetes_slug(dataset_id)}"
    profile = direct_odm_resource_profile(entry)
    return build_kubernetes_job_manifest(
        name=direct_odm_download_job_name(dataset_id),
        namespace=DIRECT_ODM_JOB_NAMESPACE,
        labels=kubernetes_stage_labels(
            "map-direct-odm-batch",
            batch_id,
            dataset_id,
            "source-download",
            resource_profile=profile.name,
        ),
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
    job_id = f"odm-{kubernetes_slug(dataset_id)}"
    return build_kubernetes_job_manifest(
        name=direct_odm_workspace_upload_job_name(dataset_id),
        namespace=DIRECT_ODM_JOB_NAMESPACE,
        labels=kubernetes_stage_labels(
            "map-direct-odm-batch", batch_id, dataset_id, "workspace-upload"
        ),
        active_deadline_seconds=43200,
        containers=[
            _workspace_upload_container(
                str(entry["set_prefix"]).strip("/"),
                f"/workspace/{job_id}",
            )
        ],
        volumes=[_scratch_workspace_volume(), {"name": "rclone-config", "emptyDir": {}}],
    )


def _download_container(
    source_prefix: str,
    workdir: str,
    profile: DirectOdmResourceProfile,
) -> dict[str, Any]:
    """Return the low-resource rclone container for source imagery."""

    return build_rclone_container(
        name="download",
        script=(
            f"rm -rf '{workdir}'\n"
            + f"mkdir -p '{workdir}/images'\n"
            + f"rclone copy 's3:ihv-cenic/{source_prefix}/' '{workdir}/images' \\\n  --config /config/rclone/rclone.conf \\\n  --filter '- derivatives/**' \\\n  --filter '- output/**' \\\n  --filter '- **/output/**' \\\n  --filter '+ *.jpg' \\\n  --filter '+ *.jpeg' \\\n  --filter '+ *.JPG' \\\n  --filter '+ *.JPEG' \\\n  --filter '+ *.tiff' \\\n  --filter '+ *.tif' \\\n  --filter '+ *.TIFF' \\\n  --filter '+ *.TIF' \\\n  --filter '- *'\n"
            + f"test -n \"$(find '{workdir}/images' -type f -print -quit)\"\n"
        ),
        resources=kubernetes_job_resources(
            cpu=profile.download_cpu,
            memory=profile.download_memory,
            ephemeral_request=profile.download_ephemeral_request,
            ephemeral_limit=profile.download_ephemeral_limit,
        ),
        volume_mounts=volume_mounts("workspace", "/workspace")
        + volume_mounts("rclone-config", "/config/rclone"),
    )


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
        "resources": kubernetes_job_resources(
            cpu=profile.cpu,
            memory=profile.memory,
            ephemeral_request=profile.ephemeral_request,
            ephemeral_limit=profile.ephemeral_limit,
        ),
        "volumeMounts": volume_mounts("workspace", "/workspace"),
    }


def _workspace_upload_container(source_prefix: str, workdir: str) -> dict[str, Any]:
    """Return the rclone container that publishes then removes the completed workspace."""

    return build_rclone_container(
        name="upload",
        script=(
            f"test -d '{workdir}'\n"
            + f"rm -rf '{workdir}/images'\n"
            + f"rclone copy '{workdir}' 's3:ihv-cenic/{source_prefix}/derivatives/odm/' \\\n  --config /config/rclone/rclone.conf \\\n  --exclude 'images/**'\n"
            + f"rm -rf '{workdir}'\n"
        ),
        resources=kubernetes_job_resources(
            cpu="1", memory="2Gi", ephemeral_request="2Gi", ephemeral_limit="10Gi"
        ),
        volume_mounts=volume_mounts("workspace", "/workspace")
        + volume_mounts("rclone-config", "/config/rclone"),
    )


def _scratch_workspace_volume() -> dict[str, Any]:
    """Return the shared CephFS workspace volume definition."""

    return {
        "name": "workspace",
        "persistentVolumeClaim": {"claimName": DIRECT_ODM_SCRATCH_CLAIM},
    }


def _odm_options(asset_class: str) -> str:
    """Return source-class-specific ODM command options."""

    if asset_class == "drone_multispectral":
        return "--radiometric-calibration camera"
    if asset_class == "drone_rgb_image":
        return "--fast-orthophoto"
    raise ValueError(f"unsupported direct ODM asset class: {asset_class}")


__all__ = [
    "DIRECT_ODM_JOB_NAMESPACE",
    "DIRECT_ODM_SCRATCH_CLAIM",
    "build_direct_odm_download_job",
    "build_direct_odm_job",
    "build_direct_odm_workspace_upload_job",
    "direct_odm_download_job_name",
    "direct_odm_job_name",
    "direct_odm_workspace_upload_job_name",
]
