"""Render low-resource source-download and publication Jobs for I360 stitching."""

# ruff: noqa: E501

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Literal

from ingestion.media.i360_stitch_job_support import (
    I360_STITCH_JOB_NAMESPACE,
    I360_STITCH_SCRATCH_CLAIM,
    i360_scratch_workspace_volume,
    i360_stage_job_name,
    i360_transfer_node_selector,
    i360_workspace_id,
    validate_i360_stitch_entry,
)
from ingestion.odm.direct.batch_job_support import place_direct_odm_job
from ingestion.kubernetes.kubernetes_job_identity import kubernetes_stage_labels
from ingestion.kubernetes.kubernetes_job_manifest import (
    kubernetes_job_resources,
    volume_mounts,
)
from ingestion.kubernetes.kubernetes_rclone_container import (
    build_rclone_container,
    build_rclone_source_download_script,
    build_rclone_transfer_job,
)


_I360_SOURCE_PATTERNS = (
    "*.insv",
    "*.INSV",
    "*.lrv",
    "*.LRV",
    "*.gpx",
    "*.GPX",
    "*.csv",
    "*.CSV",
    "*.json",
    "*.JSON",
    "*.xmp",
    "*.XMP",
)
_I360TransferStage = Literal["source-download", "publish"]
_I360_TRANSFER_JOB_PREFIXES: dict[_I360TransferStage, str] = {
    "source-download": "map-i360-download",
    "publish": "map-i360-publish",
}


def i360_stitch_transfer_job_name(
    dataset_id: str,
    *,
    stage: _I360TransferStage,
    batch_id: str | None = None,
) -> str:
    """Return the bounded name for one I360 transfer stage.

    Args:
        dataset_id: Derivative dataset identifier.
        stage: Source-download or verified-publication stage.
        batch_id: Optional execution identity used to isolate retries.

    Returns:
        DNS-compatible Kubernetes Job name.

    Raises:
        ValueError: If ``stage`` is not a supported I360 transfer stage.
    """

    try:
        prefix = _I360_TRANSFER_JOB_PREFIXES[stage]
    except KeyError as error:
        raise ValueError(f"unsupported I360 transfer stage: {stage}") from error
    return i360_stage_job_name(prefix, dataset_id, batch_id=batch_id)


def build_i360_stitch_transfer_job(
    entry: Mapping[str, Any],
    *,
    stage: _I360TransferStage,
    batch_id: str,
    transfer_node: str | None = None,
    scratch_claim: str = I360_STITCH_SCRATCH_CLAIM,
) -> dict[str, Any]:
    """Build one low-resource transfer Job for a planned I360 stitch.

    Args:
        entry: Planned Media SDK panorama derivative row.
        stage: Source-download or verified-publication stage to render.
        batch_id: Execution identity shared by all three stages.
        transfer_node: Optional Kubernetes hostname for CephFS transfer work.
        scratch_claim: Existing ReadWriteMany PVC shared by all three stages.

    Returns:
        Kubernetes Job manifest for bounded source transfer or verified publication.

    Raises:
        ValueError: If the stage, derivative row, or scratch claim is invalid.
    """

    source_files = validate_i360_stitch_entry(entry)
    dataset_id = str(entry["set_id"])
    job_id = i360_workspace_id(dataset_id, batch_id)
    name = i360_stitch_transfer_job_name(
        dataset_id,
        stage=stage,
        batch_id=batch_id,
    )
    if stage == "source-download":
        container = _download_container(
            str(entry["source_prefix"]).strip("/"),
            f"/workspace/{job_id}",
            source_files=source_files,
        )
    else:
        container = _publish_container(
            str(entry["destination_prefix"]).strip("/"),
            f"/workspace/{job_id}",
        )
    job = build_rclone_transfer_job(
        name=name,
        namespace=I360_STITCH_JOB_NAMESPACE,
        labels=kubernetes_stage_labels(
            "map-i360-stitch-batch",
            batch_id,
            dataset_id,
            stage,
            resource_profile="transfer",
        ),
        container=container,
        workspace_volume=i360_scratch_workspace_volume(scratch_claim),
        node_selector=i360_transfer_node_selector(transfer_node),
    )
    return place_direct_odm_job(job)


def _download_container(
    source_prefix: str,
    workdir: str,
    *,
    source_files: Sequence[str] = (),
) -> dict[str, Any]:
    """Return the rclone source-copy container for raw INSV media and sidecars.

    Args:
        source_prefix: Canonical S3 prefix containing the raw source set.
        workdir: Batch-isolated CephFS workspace for the downloaded source files.
        source_files: Optional validated relative INSV paths to copy instead of the full prefix.

    Returns:
        Low-resource rclone container with either exact-file or prefix-wide filters.
    """

    return build_rclone_container(
        name="download",
        script=build_rclone_source_download_script(
            source_prefix=source_prefix,
            workdir=workdir,
            destination_name="source",
            include_patterns=(
                tuple(f"/{path}" for path in source_files)
                if source_files
                else _I360_SOURCE_PATTERNS
            ),
            required_file_pattern="*.insv",
        ),
        resources=kubernetes_job_resources(
            cpu="2",
            memory="8Gi",
            ephemeral_request="10Gi",
            ephemeral_limit="50Gi",
        ),
        volume_mounts=volume_mounts("workspace", "/workspace"),
    )


def _publish_container(destination_prefix: str, workdir: str) -> dict[str, Any]:
    """Return the rclone publication container for output and validation metadata.

    Args:
        destination_prefix: Canonical S3 prefix for the stitched derivative.
        workdir: Batch-isolated CephFS workspace containing validated processor output.

    Returns:
        Low-resource rclone container that verifies uploads before cleanup. It publishes the
        JSON metadata and the MediaSDK log of each segment.
    """

    destination = f"s3:ihv-cenic/{destination_prefix}/"
    return build_rclone_container(
        name="publish",
        script=(
            f"test -s '{workdir}/output/stabilized.mp4'\n"
            + f"test -s '{workdir}/metadata/stabilized.validation.json'\n"
            + f"rclone copy '{workdir}/output' '{destination}' \\\n  --config /config/rclone/rclone.conf \\\n  --include 'stabilized.mp4' \\\n  --exclude '*'\n"
            + f"rclone copy '{workdir}/metadata' '{destination}metadata/' \\\n  --config /config/rclone/rclone.conf \\\n  --include '*.json' \\\n  --include '*.mediasdk.log' \\\n  --exclude '*'\n"
            + f"rclone lsl '{destination}stabilized.mp4' --config /config/rclone/rclone.conf\n"
            + f"rclone lsl '{destination}metadata/stabilized.validation.json' --config /config/rclone/rclone.conf\n"
            + f"rm -rf '{workdir}'\n"
        ),
        volume_mounts=volume_mounts("workspace", "/workspace"),
    )


__all__ = [
    "build_i360_stitch_transfer_job",
    "i360_stitch_transfer_job_name",
]
