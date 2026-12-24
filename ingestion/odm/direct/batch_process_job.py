"""Render the high-resource direct-ODM processor Kubernetes Job.

Resource-profile selection and processor-script generation remain in their focused modules;
shared namespace, scratch-PVC, and bounded-name contracts belong to
:mod:`ingestion.odm.direct.batch_job_support`.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ingestion.odm.direct.batch_job_support import (
    DIRECT_ODM_JOB_NAMESPACE,
    direct_odm_job_name,
    direct_odm_scratch_workspace_volume,
    place_direct_odm_job,
)
from ingestion.odm.direct.batch_process_scripts import build_process_script
from ingestion.odm.direct.batch_profiles import (
    DirectOdmResourceProfile,
    direct_odm_resource_profile,
)
from ingestion.kubernetes.kubernetes_job_identity import kubernetes_stage_labels
from ingestion.kubernetes.kubernetes_job_manifest import (
    build_kubernetes_job_manifest,
    kubernetes_job_resources,
    volume_mounts,
)
from common.values.text_values import identifier_slug as _identifier_slug

# ODM 3.6.2 with our patches and the pose scripts of ingestion/odm/image, built from e536de24a.
DIRECT_ODM_PROCESS_IMAGE = "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-odm@sha256:05270f9961ea68d8404e42f4ea863dd50eccb4922710d272ce601018f0226ed0"  # noqa: E501


def build_direct_odm_job(
    entry: Mapping[str, Any], *, batch_id: str, require_metadata: bool = False
) -> dict[str, Any]:
    """Build the processor Job for an approved source set already on CephFS.

    Args:
        entry: Approved direct-ODM dataset entry.
        batch_id: Durable ID of the manifest batch that owns the Job.

    Returns:
        Kubernetes Job manifest with the selected processor resource profile.
    """

    dataset_id = str(entry["dataset_id"])
    job_id = f"odm-{_identifier_slug(dataset_id)}"
    profile = direct_odm_resource_profile(entry)
    labels = kubernetes_stage_labels(
        "map-direct-odm-batch",
        batch_id,
        dataset_id,
        "direct-odm",
        resource_profile=profile.name,
    )
    job = build_kubernetes_job_manifest(
        name=direct_odm_job_name(dataset_id),
        namespace=DIRECT_ODM_JOB_NAMESPACE,
        labels=labels,
        active_deadline_seconds=172800,
        containers=[
            _process_container(
                job_id,
                f"/workspace/{job_id}",
                _odm_options(str(entry["asset_class"])),
                profile,
                entry,
                require_metadata=require_metadata,
            )
        ],
        volumes=[direct_odm_scratch_workspace_volume()],
    )
    return place_direct_odm_job(job)


def _process_container(
    job_id: str,
    workdir: str,
    odm_options: str,
    profile: DirectOdmResourceProfile,
    entry: Mapping[str, Any],
    *,
    require_metadata: bool,
) -> dict[str, Any]:
    """Build the CPU-only ODM processor container for one approved entry.

    Args:
        job_id: Kubernetes-safe workspace identifier.
        workdir: CephFS workspace containing downloaded source imagery.
        odm_options: Source-class-specific ODM command options.
        profile: Selected CPU, memory, scratch, and GDAL-cache profile.
        entry: Approved direct-ODM dataset entry.

    Returns:
        Kubernetes container manifest with the rendered processor script.
    """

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
                require_metadata=require_metadata,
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


def _odm_options(asset_class: str) -> str:
    """Return source-class-specific ODM command options.

    Args:
        asset_class: Approved source asset classification.

    Returns:
        ODM arguments required by the supported source class.

    Raises:
        ValueError: If the asset class has no direct-ODM processor contract.
    """

    quality_options = (
        "--feature-quality high --pc-quality high --orthophoto-compression DEFLATE"
        " --skip-3dmodel"
    )
    if asset_class == "drone_multispectral":
        return quality_options + " --radiometric-calibration camera --primary-band auto"
    if asset_class == "drone_rgb_image":
        return quality_options
    raise ValueError(f"unsupported direct ODM asset class: {asset_class}")


__all__ = ["DIRECT_ODM_PROCESS_IMAGE", "build_direct_odm_job"]
