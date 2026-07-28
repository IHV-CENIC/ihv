"""Build Kubernetes manifest lists for planned I360 Media SDK stitch jobs."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from map.ingestion.i360_stitch_jobs import build_i360_stitch_job_set
from map.ingestion.i360_stitch_jobs import I360_STITCH_SCRATCH_CLAIM
from map.ingestion.summary_helpers import sorted_string_counts
from scripts.json_helpers import write_json


def i360_stitch_derivative_jobs(report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Return planned I360 panorama derivative jobs from a derivative report."""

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
    """Build a Kubernetes ``List`` containing all I360 stitch stage Jobs."""

    if not process_image:
        raise ValueError("process_image is required for I360 stitch Jobs")
    items: list[dict[str, Any]] = []
    for job in i360_stitch_derivative_jobs(report):
        items.extend(
            build_i360_stitch_job_set(
                job,
                batch_id=batch_id,
                process_image=process_image,
                transfer_node=transfer_node,
                scratch_claim=scratch_claim,
            )
        )
    return {"apiVersion": "v1", "kind": "List", "items": items}


def summarize_i360_stitch_kubernetes_list(
    manifest: Mapping[str, Any],
) -> dict[str, Any]:
    """Return stable counts for a generated I360 stitching manifest list."""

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
    """Read a derivative report and write a Kubernetes List for I360 stitching."""

    report_file = Path(report_path)
    output_file = Path(output_path)
    report = json.loads(report_file.read_text(encoding="utf-8"))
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
