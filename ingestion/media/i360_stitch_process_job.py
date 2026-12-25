"""Render the GPU-scheduled Media SDK processor Job for I360 stitching."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from common.values.numeric_values import nonnegative_int_or_none
from ingestion.media.i360_stitch_job_support import (
    I360_STITCH_JOB_NAMESPACE,
    I360_STITCH_SCRATCH_CLAIM,
    i360_scratch_workspace_volume,
    i360_stage_job_name,
    i360_workspace_id,
    validate_i360_stitch_entry,
)
from ingestion.media.i360_stitch_process_scripts import build_stitch_process_script
from ingestion.odm.direct.batch_job_support import place_direct_odm_job
from ingestion.kubernetes.kubernetes_job_identity import kubernetes_stage_labels
from ingestion.kubernetes.kubernetes_job_manifest import (
    build_kubernetes_job_manifest,
    kubernetes_job_resources,
    volume_mounts,
)


# The stitch reserves CPU and memory by the total source bytes of the set. On December 25 NRP
# Prometheus measured a 4.9 GiB peak working set for an 80 MB set at 7680x3840. As the
# direct-ODM classes do, the small class adds 20% and rounds up to 4 GiB. A larger set, or a
# row without a size, keeps the full reservation until a larger run is measured.
_SMALL_SET_BYTES = 2 * 1024**3
_SMALL_SET_RESERVATION = ("8", "8Gi")
_FULL_RESERVATION = ("16", "96Gi")


def _stitch_reservation(entry: Mapping[str, Any]) -> tuple[str, str]:
    """Return the CPU and memory reservation for the source size of one set.

    Args:
        entry: Planned Media SDK panorama row with an optional ``source_total_size``.

    Returns:
        CPU and memory quantities for the stitch container.
    """

    size = nonnegative_int_or_none(entry.get("source_total_size"))
    if size and size <= _SMALL_SET_BYTES:
        return _SMALL_SET_RESERVATION
    return _FULL_RESERVATION


def i360_stitch_process_job_name(
    dataset_id: str,
    *,
    batch_id: str | None = None,
) -> str:
    """Return the bounded Media SDK processor Job name.

    Args:
        dataset_id: Derivative dataset identifier.
        batch_id: Optional execution identity used to isolate retries.

    Returns:
        DNS-compatible Kubernetes Job name.
    """

    return i360_stage_job_name("map-i360-stitch", dataset_id, batch_id=batch_id)


def build_i360_stitch_process_job(
    entry: Mapping[str, Any],
    *,
    batch_id: str,
    process_image: str,
    scratch_claim: str = I360_STITCH_SCRATCH_CLAIM,
) -> dict[str, Any]:
    """Build the high-resource Media SDK processor Job for one I360 stitch.

    Args:
        entry: Planned Media SDK panorama derivative row.
        batch_id: Execution identity shared by all three stages.
        process_image: Immutable image containing the Media SDK adapter.
        scratch_claim: Existing ReadWriteMany PVC shared by all three stages.

    Returns:
        GPU-scheduled Kubernetes Job manifest for stitching and validation.

    Raises:
        ValueError: If the derivative row or scratch claim is invalid.
    """

    validate_i360_stitch_entry(entry)
    cpu, memory = _stitch_reservation(entry)
    dataset_id = str(entry["set_id"])
    job_id = i360_workspace_id(dataset_id, batch_id)
    job = build_kubernetes_job_manifest(
        name=i360_stitch_process_job_name(dataset_id, batch_id=batch_id),
        namespace=I360_STITCH_JOB_NAMESPACE,
        labels=kubernetes_stage_labels(
            "map-i360-stitch-batch",
            batch_id,
            dataset_id,
            "media-sdk-stitch",
            resource_profile="media-sdk",
        ),
        active_deadline_seconds=86400,
        containers=[
            {
                "name": "stitch",
                "image": process_image,
                "command": ["/bin/bash", "-c"],
                "args": [
                    build_stitch_process_script(
                        entry,
                        job_id=job_id,
                        workdir=f"/workspace/{job_id}",
                    )
                ],
                "env": [
                    {
                        "name": "I360_MEDIA_SDK_STITCHER",
                        "value": "ihv-i360-media-sdk-stitch",
                    }
                ],
                "resources": kubernetes_job_resources(
                    cpu=cpu,
                    memory=memory,
                    ephemeral_request="20Gi",
                    ephemeral_limit="100Gi",
                    gpu="1",
                ),
                "volumeMounts": volume_mounts("workspace", "/workspace"),
            }
        ],
        volumes=[i360_scratch_workspace_volume(scratch_claim)],
        node_selector={
            "feature.node.kubernetes.io/pci-10de.present": "true",
            "kubernetes.io/os": "linux",
        },
        tolerations=[
            {
                "key": "nvidia.com/gpu",
                "operator": "Exists",
                "effect": "NoSchedule",
            }
        ],
    )
    return place_direct_odm_job(job)


__all__ = [
    "build_i360_stitch_process_job",
    "i360_stitch_process_job_name",
]
