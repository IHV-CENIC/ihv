"""Render low-resource source-download and publication Jobs for I360 stitching."""

# ruff: noqa: E501

from __future__ import annotations

import shlex
from collections.abc import Mapping, Sequence
from typing import Any

from map.ingestion.i360_stitch_job_support import (
    I360_STITCH_JOB_NAMESPACE,
    I360_STITCH_SCRATCH_CLAIM,
    i360_scratch_workspace_volume,
    i360_stage_job_name,
    i360_transfer_node_selector,
    i360_workspace_id,
    validate_i360_stitch_entry,
)
from map.ingestion.kubernetes_job_identity import kubernetes_stage_labels
from map.ingestion.kubernetes_job_manifest import (
    build_kubernetes_job_manifest,
    kubernetes_job_resources,
    volume_mounts,
)
from map.ingestion.kubernetes_rclone_container import build_rclone_container


def i360_stitch_download_job_name(
    dataset_id: str,
    *,
    batch_id: str | None = None,
) -> str:
    """Return the bounded source-copy Job name for one I360 dataset.

    Args:
        dataset_id: Derivative dataset identifier.
        batch_id: Optional execution identity used to isolate retries.

    Returns:
        DNS-compatible Kubernetes Job name.
    """

    return i360_stage_job_name("map-i360-download", dataset_id, batch_id=batch_id)


def i360_stitch_publish_job_name(
    dataset_id: str,
    *,
    batch_id: str | None = None,
) -> str:
    """Return the bounded stitched-output publication Job name.

    Args:
        dataset_id: Derivative dataset identifier.
        batch_id: Optional execution identity used to isolate retries.

    Returns:
        DNS-compatible Kubernetes Job name.
    """

    return i360_stage_job_name("map-i360-publish", dataset_id, batch_id=batch_id)


def build_i360_stitch_download_job(
    entry: Mapping[str, Any],
    *,
    batch_id: str,
    transfer_node: str | None = None,
    scratch_claim: str = I360_STITCH_SCRATCH_CLAIM,
) -> dict[str, Any]:
    """Build the source-copy Job for one planned I360 stitch.

    Args:
        entry: Planned Media SDK panorama derivative row.
        batch_id: Execution identity shared by all three stages.
        transfer_node: Optional Kubernetes hostname for CephFS transfer work.
        scratch_claim: Existing ReadWriteMany PVC shared by all three stages.

    Returns:
        Kubernetes Job manifest for bounded source transfer.

    Raises:
        ValueError: If the derivative row or scratch claim is invalid.
    """

    source_files = validate_i360_stitch_entry(entry)
    dataset_id = str(entry["set_id"])
    job_id = i360_workspace_id(dataset_id, batch_id)
    return build_kubernetes_job_manifest(
        name=i360_stitch_download_job_name(dataset_id, batch_id=batch_id),
        namespace=I360_STITCH_JOB_NAMESPACE,
        labels=kubernetes_stage_labels(
            "map-i360-stitch-batch",
            batch_id,
            dataset_id,
            "source-download",
            resource_profile="transfer",
        ),
        active_deadline_seconds=43200,
        containers=[
            _download_container(
                str(entry["source_prefix"]).strip("/"),
                f"/workspace/{job_id}",
                source_files=source_files,
            )
        ],
        volumes=[
            i360_scratch_workspace_volume(scratch_claim),
            {"name": "rclone-config", "emptyDir": {}},
        ],
        node_selector=i360_transfer_node_selector(transfer_node),
    )


def build_i360_stitch_publish_job(
    entry: Mapping[str, Any],
    *,
    batch_id: str,
    transfer_node: str | None = None,
    scratch_claim: str = I360_STITCH_SCRATCH_CLAIM,
) -> dict[str, Any]:
    """Build the publication and cleanup Job for one planned I360 stitch.

    Args:
        entry: Planned Media SDK panorama derivative row.
        batch_id: Execution identity shared by all three stages.
        transfer_node: Optional Kubernetes hostname for CephFS transfer work.
        scratch_claim: Existing ReadWriteMany PVC shared by all three stages.

    Returns:
        Kubernetes Job manifest for verified publication and workspace cleanup.

    Raises:
        ValueError: If the derivative row or scratch claim is invalid.
    """

    validate_i360_stitch_entry(entry)
    dataset_id = str(entry["set_id"])
    job_id = i360_workspace_id(dataset_id, batch_id)
    return build_kubernetes_job_manifest(
        name=i360_stitch_publish_job_name(dataset_id, batch_id=batch_id),
        namespace=I360_STITCH_JOB_NAMESPACE,
        labels=kubernetes_stage_labels(
            "map-i360-stitch-batch",
            batch_id,
            dataset_id,
            "publish",
            resource_profile="transfer",
        ),
        active_deadline_seconds=43200,
        containers=[
            _publish_container(
                str(entry["destination_prefix"]).strip("/"),
                f"/workspace/{job_id}",
            )
        ],
        volumes=[
            i360_scratch_workspace_volume(scratch_claim),
            {"name": "rclone-config", "emptyDir": {}},
        ],
        node_selector=i360_transfer_node_selector(transfer_node),
    )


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
        script=_download_script(source_prefix, workdir, source_files),
        resources=kubernetes_job_resources(
            cpu="2",
            memory="8Gi",
            ephemeral_request="10Gi",
            ephemeral_limit="50Gi",
        ),
        volume_mounts=volume_mounts("workspace", "/workspace")
        + volume_mounts("rclone-config", "/config/rclone"),
    )


def _download_script(
    source_prefix: str,
    workdir: str,
    source_files: Sequence[str],
) -> str:
    """Return source-copy shell with exact-file or prefix-wide rclone filters.

    Args:
        source_prefix: Canonical S3 prefix containing the raw source set.
        workdir: Batch-isolated CephFS workspace for the downloaded source files.
        source_files: Optional validated relative INSV paths to copy instead of the full prefix.

    Returns:
        POSIX shell that materializes eligible raw media and requires at least one INSV file.
    """

    if source_files:
        filters = " ".join(shlex.quote("+ /" + path) for path in source_files)
        return (
            f"rm -rf '{workdir}'\n"
            + f"mkdir -p '{workdir}/source'\n"
            + f"rclone copy 's3:ihv-cenic/{source_prefix}/' '{workdir}/source' "
            + "--config /config/rclone/rclone.conf "
            + "--filter '- derivatives/**' --filter '- output/**' "
            + "--filter '- **/output/**' "
            + f"--filter {filters} --filter '- *'\n"
            + f"test -n \"$(find '{workdir}/source' -type f -iname '*.insv' -print -quit)\"\n"
        )
    return (
        f"rm -rf '{workdir}'\n"
        + f"mkdir -p '{workdir}/source'\n"
        + f"rclone copy 's3:ihv-cenic/{source_prefix}/' '{workdir}/source' \\\n  --config /config/rclone/rclone.conf \\\n  --filter '- derivatives/**' \\\n  --filter '- output/**' \\\n  --filter '- **/output/**' \\\n  --filter '+ *.insv' \\\n  --filter '+ *.INSV' \\\n  --filter '+ *.lrv' \\\n  --filter '+ *.LRV' \\\n  --filter '+ *.gpx' \\\n  --filter '+ *.GPX' \\\n  --filter '+ *.csv' \\\n  --filter '+ *.CSV' \\\n  --filter '+ *.json' \\\n  --filter '+ *.JSON' \\\n  --filter '+ *.xmp' \\\n  --filter '+ *.XMP' \\\n  --filter '- *'\n"
        + f"test -n \"$(find '{workdir}/source' -type f -iname '*.insv' -print -quit)\"\n"
    )


def _publish_container(destination_prefix: str, workdir: str) -> dict[str, Any]:
    """Return the rclone publication container for output and validation metadata.

    Args:
        destination_prefix: Canonical S3 prefix for the stitched derivative.
        workdir: Batch-isolated CephFS workspace containing validated processor output.

    Returns:
        Low-resource rclone container that verifies uploads before cleanup.
    """

    destination = f"s3:ihv-cenic/{destination_prefix}/"
    return build_rclone_container(
        name="publish",
        script=(
            f"test -s '{workdir}/output/stabilized.mp4'\n"
            + f"test -s '{workdir}/metadata/stabilized.validation.json'\n"
            + f"rclone copy '{workdir}/output' '{destination}' \\\n  --config /config/rclone/rclone.conf \\\n  --include 'stabilized.mp4' \\\n  --exclude '*'\n"
            + f"rclone copy '{workdir}/metadata' '{destination}metadata/' \\\n  --config /config/rclone/rclone.conf \\\n  --include '*.json' \\\n  --exclude '*'\n"
            + f"rclone lsl '{destination}stabilized.mp4' --config /config/rclone/rclone.conf\n"
            + f"rclone lsl '{destination}metadata/stabilized.validation.json' --config /config/rclone/rclone.conf\n"
            + f"rm -rf '{workdir}'\n"
        ),
        resources=kubernetes_job_resources(
            cpu="1", memory="2Gi", ephemeral_request="2Gi", ephemeral_limit="10Gi"
        ),
        volume_mounts=volume_mounts("workspace", "/workspace")
        + volume_mounts("rclone-config", "/config/rclone"),
    )


__all__ = [
    "build_i360_stitch_download_job",
    "build_i360_stitch_publish_job",
    "i360_stitch_download_job_name",
    "i360_stitch_publish_job_name",
]
