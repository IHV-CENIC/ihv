"""Render Kubernetes Jobs for Media-SDK-backed I360 panorama stitching."""

# ruff: noqa: E501

from __future__ import annotations

import hashlib
import re
import shlex
from collections.abc import Mapping, Sequence
from typing import Any

from map.ingestion.i360_stitch_process_scripts import build_stitch_process_script
from map.ingestion.kubernetes_job_support import (
    bounded_kubernetes_job_name,
    build_kubernetes_job_manifest,
    build_rclone_container,
    kubernetes_job_resources,
    kubernetes_slug,
    kubernetes_stage_labels,
    volume_mounts,
)

I360_STITCH_JOB_NAMESPACE = "ihv-cenic"
I360_STITCH_SCRATCH_CLAIM = "map-direct-odm-scratch"


def i360_stitch_download_job_name(dataset_id: str, *, batch_id: str | None = None) -> str:
    """Return the bounded source-copy Job name for one I360 dataset."""

    return _job_name("map-i360-download", dataset_id, batch_id=batch_id)


def i360_stitch_process_job_name(dataset_id: str, *, batch_id: str | None = None) -> str:
    """Return the bounded Media SDK processor Job name for one I360 dataset."""

    return _job_name("map-i360-stitch", dataset_id, batch_id=batch_id)


def i360_stitch_publish_job_name(dataset_id: str, *, batch_id: str | None = None) -> str:
    """Return the bounded stitched-output publication Job name for one I360 dataset."""

    return _job_name("map-i360-publish", dataset_id, batch_id=batch_id)


def build_i360_stitch_download_job(
    entry: Mapping[str, Any],
    *,
    batch_id: str,
    transfer_node: str | None = None,
    scratch_claim: str = I360_STITCH_SCRATCH_CLAIM,
) -> dict[str, Any]:
    """Build the low-resource source-copy Job for one planned I360 stitch."""

    _require_i360_stitch_entry(entry)
    dataset_id = str(entry["set_id"])
    job_id = _workspace_id(dataset_id, batch_id)
    return build_kubernetes_job_manifest(
        name=i360_stitch_download_job_name(dataset_id, batch_id=batch_id),
        namespace=I360_STITCH_JOB_NAMESPACE,
        labels=_profile_labels(batch_id, dataset_id, "source-download", "transfer"),
        active_deadline_seconds=43200,
        containers=[
            _download_container(
                str(entry["source_prefix"]).strip("/"),
                f"/workspace/{job_id}",
                source_files=_source_files(entry),
            )
        ],
        volumes=[
            _scratch_workspace_volume(scratch_claim),
            {"name": "rclone-config", "emptyDir": {}},
        ],
        node_selector=_transfer_node_selector(transfer_node),
    )


def build_i360_stitch_process_job(
    entry: Mapping[str, Any],
    *,
    batch_id: str,
    process_image: str,
    scratch_claim: str = I360_STITCH_SCRATCH_CLAIM,
) -> dict[str, Any]:
    """Build the high-resource Media SDK processor Job for one planned I360 stitch."""

    _require_i360_stitch_entry(entry)
    dataset_id = str(entry["set_id"])
    job_id = _workspace_id(dataset_id, batch_id)
    return build_kubernetes_job_manifest(
        name=i360_stitch_process_job_name(dataset_id, batch_id=batch_id),
        namespace=I360_STITCH_JOB_NAMESPACE,
        labels=_profile_labels(batch_id, dataset_id, "media-sdk-stitch", "media-sdk"),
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
                    cpu="16",
                    memory="96Gi",
                    ephemeral_request="20Gi",
                    ephemeral_limit="100Gi",
                    gpu="1",
                ),
                "volumeMounts": volume_mounts("workspace", "/workspace"),
            }
        ],
        volumes=[_scratch_workspace_volume(scratch_claim)],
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


def build_i360_stitch_publish_job(
    entry: Mapping[str, Any],
    *,
    batch_id: str,
    transfer_node: str | None = None,
    scratch_claim: str = I360_STITCH_SCRATCH_CLAIM,
) -> dict[str, Any]:
    """Build the low-resource publication and cleanup Job for one I360 stitch."""

    _require_i360_stitch_entry(entry)
    dataset_id = str(entry["set_id"])
    job_id = _workspace_id(dataset_id, batch_id)
    return build_kubernetes_job_manifest(
        name=i360_stitch_publish_job_name(dataset_id, batch_id=batch_id),
        namespace=I360_STITCH_JOB_NAMESPACE,
        labels=_profile_labels(batch_id, dataset_id, "publish", "transfer"),
        active_deadline_seconds=43200,
        containers=[
            _publish_container(
                str(entry["destination_prefix"]).strip("/"),
                f"/workspace/{job_id}",
            )
        ],
        volumes=[
            _scratch_workspace_volume(scratch_claim),
            {"name": "rclone-config", "emptyDir": {}},
        ],
        node_selector=_transfer_node_selector(transfer_node),
    )


def build_i360_stitch_job_set(
    entry: Mapping[str, Any],
    *,
    batch_id: str,
    process_image: str,
    transfer_node: str | None = None,
    scratch_claim: str = I360_STITCH_SCRATCH_CLAIM,
) -> list[dict[str, Any]]:
    """Return source-copy, processor, and publication Jobs for one derivative row."""

    return [
        build_i360_stitch_download_job(
            entry,
            batch_id=batch_id,
            transfer_node=transfer_node,
            scratch_claim=scratch_claim,
        ),
        build_i360_stitch_process_job(
            entry,
            batch_id=batch_id,
            process_image=process_image,
            scratch_claim=scratch_claim,
        ),
        build_i360_stitch_publish_job(
            entry,
            batch_id=batch_id,
            transfer_node=transfer_node,
            scratch_claim=scratch_claim,
        ),
    ]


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
    """Return the rclone publication container for stitched output and validation metadata."""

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


def _require_i360_stitch_entry(entry: Mapping[str, Any]) -> None:
    """Raise if a derivative row cannot be rendered as an I360 stitch Job set."""

    if str(entry.get("source_asset_class") or "") != "i360_row_video":
        raise ValueError("expected i360_row_video derivative job")
    if str(entry.get("product_name") or "") != "panorama":
        raise ValueError("expected I360 panorama derivative job")
    if str(entry.get("required_tool") or "") != "i360_media_sdk":
        raise ValueError("expected i360_media_sdk derivative job")
    for key in ("set_id", "source_prefix", "destination_prefix"):
        if not str(entry.get(key) or "").strip():
            raise ValueError(f"I360 stitch job is missing {key}")
    _source_files(entry)


def _source_files(entry: Mapping[str, Any]) -> list[str]:
    """Return optional INSV paths relative to an I360 source prefix."""

    configured = entry.get("source_files")
    if configured is None:
        return []
    if isinstance(configured, str) or not isinstance(configured, Sequence):
        raise ValueError("I360 source_files must be a list of relative .insv paths")

    source_files: list[str] = []
    for value in configured:
        path = str(value).replace("\\", "/").strip().strip("/")
        if (
            not path
            or path.startswith("../")
            or "/../" in path
            or not path.lower().endswith(".insv")
        ):
            raise ValueError("I360 source_files must contain safe relative .insv paths")
        source_files.append(path)
    return sorted(set(source_files))


def _scratch_workspace_volume(scratch_claim: str) -> dict[str, Any]:
    """Return one validated shared-workspace PVC volume definition."""

    claim_name = str(scratch_claim).strip()
    if not re.fullmatch(r"[a-z0-9]([-a-z0-9]*[a-z0-9])?", claim_name):
        raise ValueError("I360 scratch_claim must be a valid Kubernetes PVC name")

    return {
        "name": "workspace",
        "persistentVolumeClaim": {"claimName": claim_name},
    }


def _transfer_node_selector(transfer_node: str | None) -> dict[str, str] | None:
    """Return an optional stable host pin for source-download and publish Jobs."""

    if not transfer_node:
        return None
    return {"kubernetes.io/hostname": transfer_node, "kubernetes.io/os": "linux"}


def _profile_labels(
    batch_id: str,
    dataset_id: str,
    stage: str,
    profile: str,
) -> dict[str, str]:
    """Add a resource-profile label to the standard Job labels."""

    labels = _labels(batch_id, dataset_id, stage)
    labels["ihv.cenic/resource-profile"] = profile
    return labels


def _labels(batch_id: str, dataset_id: str, stage: str) -> dict[str, str]:
    """Return I360-specific identity labels for one stitching stage."""

    return kubernetes_stage_labels(
        "map-i360-stitch-batch",
        batch_id,
        dataset_id,
        stage,
    )


def _job_name(prefix: str, dataset_id: str, *, batch_id: str | None = None) -> str:
    """Build a bounded Kubernetes name that remains distinct after slug truncation."""

    run_id = f"{batch_id}:{dataset_id}" if batch_id else dataset_id
    return bounded_kubernetes_job_name(prefix, dataset_id, hash_value=run_id)


def _workspace_id(dataset_id: str, batch_id: str) -> str:
    """Return a batch-isolated shared workspace name for one derivative."""

    digest = hashlib.sha1(f"{batch_id}:{dataset_id}".encode("utf-8")).hexdigest()[:8]
    return f"i360-{kubernetes_slug(dataset_id)[:48]}-{digest}".rstrip("-")


__all__ = [
    "I360_STITCH_JOB_NAMESPACE",
    "I360_STITCH_SCRATCH_CLAIM",
    "build_i360_stitch_download_job",
    "build_i360_stitch_job_set",
    "build_i360_stitch_process_job",
    "build_i360_stitch_publish_job",
    "i360_stitch_download_job_name",
    "i360_stitch_process_job_name",
    "i360_stitch_publish_job_name",
]
