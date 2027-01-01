"""Render the high-resource direct-ODM processor Kubernetes Job, or one of its stage Jobs.

Resource-profile selection and processor-script generation remain in their focused modules;
shared namespace, scratch-PVC, and bounded-name contracts belong to
:mod:`ingestion.odm.direct.batch_job_support`. A staged processor
(:mod:`ingestion.odm.direct.processor_stages`) runs one Job per stage on the same workspace.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ingestion.odm.direct.batch_job_support import (
    DIRECT_ODM_JOB_NAMESPACE,
    direct_odm_job_name,
    direct_odm_scratch_workspace_volume,
    direct_odm_stage_job_name,
    place_direct_odm_job,
)
from ingestion.odm.direct.batch_process_scripts import (
    build_process_script,
    build_stage_process_script,
)
from ingestion.odm.direct.batch_profiles import (
    DirectOdmResourceProfile,
    direct_odm_resource_profile,
    direct_odm_stage_profile,
)
from ingestion.odm.direct.processor_stages import checked_stage, staged_processor
from ingestion.kubernetes.kubernetes_job_identity import kubernetes_stage_labels
from ingestion.kubernetes.kubernetes_job_manifest import (
    build_kubernetes_job_manifest,
    kubernetes_job_resources,
    volume_mounts,
)
from common.values.text_values import identifier_slug as _identifier_slug

# ODM 3.6.2 with our patches and the pose scripts of ingestion/odm/image, built from e536de24a.
DIRECT_ODM_PROCESS_IMAGE = "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-odm@sha256:0d1489ca2ec61eb75d035f6f088232dc7b0ba5f7a9b19d9932ba75b6a922170e"  # noqa: E501
# Vertices of the 2.5D mesh of an entry without odm_mesh_size: five times the ODM default.
DEFAULT_ODM_MESH_SIZE = 1_000_000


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
                build_process_script(
                    entry,
                    job_id=job_id,
                    workdir=f"/workspace/{job_id}",
                    odm_options=_odm_options(entry),
                    profile=profile,
                    require_metadata=require_metadata,
                ),
                profile,
            )
        ],
        volumes=[direct_odm_scratch_workspace_volume()],
    )
    return place_direct_odm_job(job)


def build_direct_odm_stage_job(
    entry: Mapping[str, Any], *, stage: str, batch_id: str, job_name: str | None = None
) -> dict[str, Any]:
    """Build one stage Job of a staged processor on the shared CephFS workspace.

    The Job has the processor labels, so the processor admission counts it, and an
    ``ihv.cenic/odm-stage`` label. Its CPU and memory come from the stage profile. The claim
    workspace makes the Job require us-west. Its Pod failure policy keeps an OOM kill as the
    failure reason of the Job (:data:`OOM_FAILURE_POLICY`).

    Args:
        entry: Approved ``cephfs_staged`` multispectral entry with prepared metadata.
        stage: ``sparse``, ``depthmaps``, ``dense``, or ``products``.
        batch_id: Durable ID of the manifest batch that owns the Job.
        job_name: Optional name, such as a retry name. The default is the stage Job name.

    Returns:
        Kubernetes Job manifest of the stage.

    Raises:
        ValueError: If the entry is not staged or not multispectral, or the stage is unknown.
    """

    if not staged_processor(entry):
        raise ValueError("stage Jobs need an entry with workspace_mode cephfs_staged")
    stage = checked_stage(stage)
    dataset_id = str(entry["dataset_id"])
    job_id = f"odm-{_identifier_slug(dataset_id)}"
    profile = direct_odm_stage_profile(entry, stage)
    labels = kubernetes_stage_labels(
        "map-direct-odm-batch",
        batch_id,
        dataset_id,
        "direct-odm",
        resource_profile=profile.name,
    ) | {"ihv.cenic/odm-stage": stage}
    script = build_stage_process_script(
        entry,
        stage=stage,
        job_id=job_id,
        workdir=f"/workspace/{job_id}",
        odm_options=_odm_options(entry),
        profile=profile,
    )
    job = build_kubernetes_job_manifest(
        name=job_name or direct_odm_stage_job_name(dataset_id, stage),
        namespace=DIRECT_ODM_JOB_NAMESPACE,
        labels=labels,
        active_deadline_seconds=172800,
        containers=[_process_container(script, profile)],
        volumes=[direct_odm_scratch_workspace_volume()],
    )
    job["spec"]["podFailurePolicy"] = OOM_FAILURE_POLICY
    return place_direct_odm_job(job)


# An OOM kill ends the container with exit code 137. The Job keeps that code in its Failed
# condition after Kubernetes removes the Pod, so a retry can raise the memory of the stage. A
# Pod that a node drain or a preemption ends counts as an ordinary failure first, because the
# kill of a drain also gives 137.
OOM_EXIT_CODE = 137
OOM_FAILURE_POLICY: dict[str, Any] = {
    "rules": [
        {
            "action": "Count",
            "onPodConditions": [{"type": "DisruptionTarget", "status": "True"}],
        },
        {
            "action": "FailJob",
            "onExitCodes": {
                "containerName": "process",
                "operator": "In",
                "values": [OOM_EXIT_CODE],
            },
        },
    ]
}


def _process_container(script: str, profile: DirectOdmResourceProfile) -> dict[str, Any]:
    """Build the CPU-only ODM processor container that runs one rendered script.

    Args:
        script: Rendered processor or stage script.
        profile: Selected CPU, memory, scratch, and GDAL-cache profile.

    Returns:
        Kubernetes container manifest with the rendered processor script.
    """

    return {
        "name": "process",
        "image": DIRECT_ODM_PROCESS_IMAGE,
        "command": ["/bin/bash", "-c"],
        "args": [script],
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


def _odm_options(entry: Mapping[str, Any]) -> str:
    """Return the ODM command options of an entry: those of its source class and its mesh size.

    Args:
        entry: Approved entry with its source asset classification.

    Returns:
        ODM arguments required by the supported source class, and ``--mesh-size`` with the
        mesh size of the entry.

    Raises:
        ValueError: If the asset class has no direct-ODM processor contract, or the mesh size
            is not a positive integer.
    """

    asset_class = str(entry["asset_class"])
    quality_options = (
        "--feature-quality high --pc-quality high --orthophoto-compression DEFLATE"
        " --skip-3dmodel"
    )
    if asset_class == "drone_multispectral":
        options = quality_options + " --radiometric-calibration camera --primary-band auto"
    elif asset_class == "drone_rgb_image":
        options = quality_options
    else:
        raise ValueError(f"unsupported direct ODM asset class: {asset_class}")
    return f"{options} --mesh-size {odm_mesh_size(entry)}"


def odm_mesh_size(entry: Mapping[str, Any]) -> int:
    """Return the ``odm_mesh_size`` of an entry, or ``DEFAULT_ODM_MESH_SIZE``.

    The value is the vertex count of the 2.5D mesh. ODM makes 200,000 vertices by default. In
    five sets, a mesh of 1,000,000 vertices never covered less ground, painted smaller patches
    where no photo saw the ground, and cost only a longer products stage with the same memory
    (tmp/tasks/map/mesh-size-0101/README.md#result-january-1-utc).

    Raises:
        ValueError: If the value is not a positive integer.
    """

    value = entry.get("odm_mesh_size")
    if value is None:
        return DEFAULT_ODM_MESH_SIZE
    if type(value) is not int or value <= 0:
        raise ValueError(f"odm_mesh_size must be a positive integer: {value!r}")
    return value


__all__ = [
    "DEFAULT_ODM_MESH_SIZE",
    "DIRECT_ODM_PROCESS_IMAGE",
    "OOM_EXIT_CODE",
    "OOM_FAILURE_POLICY",
    "build_direct_odm_job",
    "build_direct_odm_stage_job",
    "odm_mesh_size",
]
