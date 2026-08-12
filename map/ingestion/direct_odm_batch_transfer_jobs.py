"""Render direct-ODM source-download and workspace-publication Jobs.

These low-resource rclone stages share transfer mechanics but remain separate from the
high-resource processor renderer. Shared namespace, scratch-PVC, and bounded-name contracts
belong to :mod:`map.ingestion.direct_odm_batch_job_support`.
"""

# ruff: noqa: E501

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from map.ingestion.direct_odm_batch_job_support import (
    DIRECT_ODM_JOB_NAMESPACE,
    direct_odm_download_job_name,
    direct_odm_scratch_workspace_volume,
    direct_odm_workspace_upload_job_name,
)
from map.ingestion.direct_odm_batch_profiles import (
    DirectOdmResourceProfile,
    direct_odm_resource_profile,
)
from map.ingestion.kubernetes_job_identity import (
    kubernetes_slug,
    kubernetes_stage_labels,
)
from map.ingestion.kubernetes_job_manifest import (
    build_kubernetes_job_manifest,
    kubernetes_job_resources,
    volume_mounts,
)
from map.ingestion.kubernetes_rclone_container import build_rclone_container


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
        volumes=[
            direct_odm_scratch_workspace_volume(),
            {"name": "rclone-config", "emptyDir": {}},
        ],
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
        volumes=[
            direct_odm_scratch_workspace_volume(),
            {"name": "rclone-config", "emptyDir": {}},
        ],
    )


def _download_container(
    source_prefix: str,
    workdir: str,
    profile: DirectOdmResourceProfile,
) -> dict[str, Any]:
    """Build the rclone container that copies supported source imagery.

    Args:
        source_prefix: Canonical S3 prefix containing the approved source set.
        workdir: Batch-isolated CephFS workspace for downloaded imagery.
        profile: Selected resource profile supplying download reservations.

    Returns:
        Low-resource rclone container with image-only filters and a nonempty-source guard.
    """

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


def _workspace_upload_container(source_prefix: str, workdir: str) -> dict[str, Any]:
    """Build the rclone container that publishes and removes a completed workspace.

    Args:
        source_prefix: Canonical S3 prefix that owns the derivative output.
        workdir: Completed CephFS workspace to publish and remove.

    Returns:
        Low-resource rclone container with source-image exclusion and post-copy cleanup.
    """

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


__all__ = ["build_direct_odm_download_job", "build_direct_odm_workspace_upload_job"]
