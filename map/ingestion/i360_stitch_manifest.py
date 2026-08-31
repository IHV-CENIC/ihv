"""Build Kubernetes manifest lists for planned I360 Media SDK stitch jobs."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from map.ingestion.i360_stitch_job_support import I360_STITCH_SCRATCH_CLAIM
from map.ingestion.i360_stitch_process_job import build_i360_stitch_process_job
from map.ingestion.i360_stitch_transfer_jobs import (
    build_i360_stitch_transfer_job,
)
from scripts.summary_values import sorted_string_counts
from scripts.json_helpers import load_json_object, write_json


def i360_stitch_derivative_jobs(report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Return planned I360 panorama rows from a derivative report.

    Args:
        report: Derivative-planning report containing zero or more product rows.

    Returns:
        Copied Media SDK panorama rows whose status is ``planned``.
    """

    return [
        dict(job)
        for job in report.get("derivative_jobs", [])
        if isinstance(job, Mapping)
        and str(job.get("source_asset_class") or "") == "i360_row_video"
        and str(job.get("product_name") or "") == "panorama"
        and str(job.get("required_tool") or "") == "i360_media_sdk"
        and str(job.get("status") or "planned") == "planned"
    ]


def build_i360_stitch_kubernetes_list(
    report: Mapping[str, Any],
    *,
    batch_id: str,
    process_image: str,
    transfer_node: str | None = None,
    scratch_claim: str = I360_STITCH_SCRATCH_CLAIM,
) -> dict[str, Any]:
    """Build an ordered Kubernetes ``List`` for planned I360 stitches.

    Args:
        report: Derivative-planning report containing I360 panorama rows.
        batch_id: Execution identity shared by the three stages for each dataset.
        process_image: Immutable image containing the Media SDK adapter.
        transfer_node: Optional Kubernetes hostname for source and publication transfers.
        scratch_claim: Existing ReadWriteMany PVC shared by all three stages.

    Returns:
        Kubernetes ``List`` with download, process, and publish Jobs per dataset.

    Raises:
        ValueError: If the process image, derivative row, or scratch claim is invalid.
    """

    if not process_image:
        raise ValueError("process_image is required for I360 stitch Jobs")
    items: list[dict[str, Any]] = []
    for job in i360_stitch_derivative_jobs(report):
        items.extend(
            [
                build_i360_stitch_transfer_job(
                    job,
                    stage="source-download",
                    batch_id=batch_id,
                    transfer_node=transfer_node,
                    scratch_claim=scratch_claim,
                ),
                build_i360_stitch_process_job(
                    job,
                    batch_id=batch_id,
                    process_image=process_image,
                    scratch_claim=scratch_claim,
                ),
                build_i360_stitch_transfer_job(
                    job,
                    stage="publish",
                    batch_id=batch_id,
                    transfer_node=transfer_node,
                    scratch_claim=scratch_claim,
                ),
            ]
        )
    return {"apiVersion": "v1", "kind": "List", "items": items}


def summarize_i360_stitch_kubernetes_list(
    manifest: Mapping[str, Any],
) -> dict[str, Any]:
    """Return stable counts for an I360 stitching manifest.

    Args:
        manifest: Kubernetes ``List`` produced by the I360 manifest owner.

    Returns:
        Job, dataset, and per-stage counts suitable for CLI JSON output.
    """

    items = [item for item in manifest.get("items", []) if isinstance(item, Mapping)]
    stages = [
        str(dict(item.get("metadata") or {}).get("labels", {}).get("ihv.cenic/stage") or "")
        for item in items
    ]
    datasets = {
        str(dict(item.get("metadata") or {}).get("labels", {}).get("ihv.cenic/dataset") or "")
        for item in items
    }
    return {
        "by_stage": sorted_string_counts(stages),
        "dataset_count": len({item for item in datasets if item}),
        "job_count": len(items),
    }


def write_i360_stitch_kubernetes_list(
    report_path: str | Path,
    output_path: str | Path,
    *,
    batch_id: str,
    process_image: str,
    transfer_node: str | None = None,
    scratch_claim: str = I360_STITCH_SCRATCH_CLAIM,
) -> dict[str, Any]:
    """Read a derivative report and write its I360 Kubernetes manifest.

    Args:
        report_path: JSON derivative report to read.
        output_path: Destination for the rendered Kubernetes ``List``.
        batch_id: Execution identity shared by the three stages for each dataset.
        process_image: Immutable image containing the Media SDK adapter.
        transfer_node: Optional Kubernetes hostname for source and publication transfers.
        scratch_claim: Existing ReadWriteMany PVC shared by all three stages.

    Returns:
        Output path and stable manifest summary for CLI reporting.

    Raises:
        ValueError: If the process image, derivative row, or scratch claim is invalid.
    """

    report_file = Path(report_path)
    output_file = Path(output_path)
    report = load_json_object(report_file)
    manifest = build_i360_stitch_kubernetes_list(
        report,
        batch_id=batch_id,
        process_image=process_image,
        transfer_node=transfer_node,
        scratch_claim=scratch_claim,
    )
    write_json(output_file, manifest, create_parents=True, sort_keys=True)
    return {
        "output": str(output_file),
        "summary": summarize_i360_stitch_kubernetes_list(manifest),
    }


__all__ = [
    "build_i360_stitch_kubernetes_list",
    "i360_stitch_derivative_jobs",
    "summarize_i360_stitch_kubernetes_list",
    "write_i360_stitch_kubernetes_list",
]
