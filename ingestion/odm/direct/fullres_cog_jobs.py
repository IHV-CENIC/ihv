"""Render full-resolution COG conversion and publication Jobs.

The direct-ODM state machine calls this owner after a workspace upload succeeds. Direct-ODM
source and workspace transfers remain in ``batch_transfer_jobs``; processing remains
in ``batch_process_job``. This module owns the distinct download, GDAL conversion,
and verified publication manifest.
"""

# ruff: noqa: E501

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ingestion.odm.direct.batch_job_support import place_direct_odm_job
from ingestion.odm.direct.gdal_preflight import gdal_tool_preflight
from ingestion.kubernetes.kubernetes_job_identity import (
    bounded_kubernetes_job_name,
    kubernetes_stage_labels,
)
from ingestion.kubernetes.kubernetes_job_manifest import (
    build_kubernetes_job_manifest,
    kubernetes_job_resources,
    volume_mounts,
)
from ingestion.kubernetes.kubernetes_rclone_container import (
    build_rclone_container,
    rclone_config_volume,
)
from common.s3.uri import parse_s3_uri as _parse_s3_uri

FULLRES_COG_JOB_NAMESPACE = "ihv-cenic"
FULLRES_COG_PROCESS_IMAGE = "docker.io/opendronemap/odm:3.6.2@sha256:a96f56dbc4f775e352fb2b3acc472bb59f456c0948a699eb1c433659dccfbdf7"


def fullres_cog_job_name(dataset_id: str) -> str:
    """Return the bounded COG-publication Job name for a dataset.

    Args:
        dataset_id: Stable direct-ODM dataset identifier.

    Returns:
        Deterministic Kubernetes Job name no longer than 63 characters.
    """

    return bounded_kubernetes_job_name("map-cog", dataset_id)


def build_fullres_cog_job(
    entry: Mapping[str, Any],
    product: Mapping[str, Any],
    *,
    batch_id: str,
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
    job = build_kubernetes_job_manifest(
        name=fullres_cog_job_name(dataset_id),
        namespace=FULLRES_COG_JOB_NAMESPACE,
        labels=kubernetes_stage_labels(
            "map-direct-odm-batch", batch_id, dataset_id, "fullres-cog"
        ),
        active_deadline_seconds=7200,
        init_containers=[
            _cog_download_container(str(product["odm_orthophoto_uri"])),
            _cog_container(),
        ],
        containers=[_cog_upload_container(str(product["storage_uri"]))],
        volumes=[
            {"name": "work", "emptyDir": {}},
            rclone_config_volume(),
        ],
        include_linux_node_selector=False,
    )
    return place_direct_odm_job(job)


def _cog_download_container(source_uri: str) -> dict[str, Any]:
    """Build the rclone init container that materializes the ODM orthophoto.

    Args:
        source_uri: Validated ``ihv-cenic`` S3 URI for the source orthophoto.

    Returns:
        Low-resource rclone container that requires a nonempty local source.
    """

    return build_rclone_container(
        name="download",
        script=(
            f"rclone copyto '{_rclone_uri(source_uri)}' /work/input/odm_orthophoto.tif \\\n  --config /config/rclone/rclone.conf\n"
            + "test -s /work/input/odm_orthophoto.tif\n"
        ),
        resources=kubernetes_job_resources(
            cpu="2", memory="8Gi", ephemeral_request="100Gi", ephemeral_limit="300Gi"
        ),
        volume_mounts=volume_mounts("work", "/work"),
    )


def _cog_container() -> dict[str, Any]:
    """Build the fail-fast GDAL init container that creates and checks the COG.

    Returns:
        CPU-only conversion container with bounded memory, cache, and thread settings.
    """

    return {
        "name": "cog",
        "image": FULLRES_COG_PROCESS_IMAGE,
        "command": ["/bin/bash", "-c"],
        "args": [
            "set -euo pipefail\n"
            + gdal_tool_preflight()
            + "gdal_translate -of COG -co COMPRESS=DEFLATE -co PREDICTOR=2 -co BIGTIFF=IF_SAFER \\\n  -co BLOCKSIZE=512 -co NUM_THREADS=8 -co RESAMPLING=AVERAGE \\\n  /work/input/odm_orthophoto.tif /work/odm_orthophoto.cog.tif\n"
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
        "resources": kubernetes_job_resources(
            cpu="16", memory="64Gi", ephemeral_request="300Gi", ephemeral_limit="400Gi"
        ),
        "volumeMounts": volume_mounts("work", "/work"),
    }


def _cog_upload_container(destination_uri: str) -> dict[str, Any]:
    """Build the publication container that uploads and verifies the COG.

    Args:
        destination_uri: Validated ``ihv-cenic`` S3 URI for the published COG.

    Returns:
        Low-resource rclone container with a post-upload object listing check.
    """

    return build_rclone_container(
        name="upload",
        script=(
            "set -eu\n"
            f"rclone copyto /work/odm_orthophoto.cog.tif '{_rclone_uri(destination_uri)}' \\\n  --config /config/rclone/rclone.conf\n"
            f"rclone lsl '{_rclone_uri(destination_uri)}' --config /config/rclone/rclone.conf\n"
        ),
        volume_mounts=volume_mounts("work", "/work"),
        bootstrap_config=False,
    )


def _rclone_uri(uri: str) -> str:
    """Convert a validated ``ihv-cenic`` S3 URI to rclone remote-path form.

    Args:
        uri: Canonical S3 URI.

    Returns:
        Equivalent path under the configured rclone ``s3`` remote.

    Raises:
        ValueError: If the URI is outside the canonical ``ihv-cenic`` bucket.
    """

    try:
        bucket, key = _parse_s3_uri(uri)
    except ValueError as exc:
        raise ValueError(f"expected ihv-cenic S3 URI, got {uri}") from exc
    if bucket != "ihv-cenic":
        raise ValueError(f"expected ihv-cenic S3 URI, got {uri}")
    return f"s3:{bucket}/{key}"


__all__ = [
    "FULLRES_COG_JOB_NAMESPACE",
    "FULLRES_COG_PROCESS_IMAGE",
    "build_fullres_cog_job",
    "fullres_cog_job_name",
]
