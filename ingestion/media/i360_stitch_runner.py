"""Own complete I360 stitch manifest construction and serial Job execution.

Selection, summaries, and validated Job records remain private. Concrete process
and transfer builders render each stage. Runtime validation completes before
kubectl creates any Job, then execution waits for each prior stage to finish.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ingestion.media.i360_stitch_job_support import I360_STITCH_SCRATCH_CLAIM
from ingestion.media.i360_stitch_process_job import build_i360_stitch_process_job
from ingestion.media.i360_stitch_transfer_jobs import build_i360_stitch_transfer_job
from common.values.summary_values import sorted_string_counts
from common.io.json_helpers import load_json_object, write_json


_I360_STITCH_STAGE_ORDER = ("source-download", "media-sdk-stitch", "publish")


@dataclass(frozen=True)
class _PlannedI360StitchJob:
    """One validated Kubernetes Job in an I360 execution plan.

    Attributes:
        manifest: Original Kubernetes Job payload submitted to kubectl.
        dataset: Dataset identity shared by all three stitch stages.
        stage: Validated execution stage.
        name: Kubernetes Job name.
        namespace: Kubernetes namespace containing the Job.
    """

    manifest: dict[str, Any]
    dataset: str
    stage: str
    name: str
    namespace: str


def _plan_i360_stitch_jobs(manifest: Mapping[str, Any]) -> list[_PlannedI360StitchJob]:
    """Validate and order a rendered manifest by dataset and execution stage.

    Args:
        manifest: Kubernetes ``List`` payload containing rendered I360 stitch Jobs.

    Returns:
        Validated Jobs grouped by first-seen dataset and ordered by required stage.

    Raises:
        ValueError: If the manifest or any dataset's three-stage contract is invalid.
    """

    datasets: dict[str, dict[str, _PlannedI360StitchJob]] = {}
    dataset_order: list[str] = []
    for raw_item in _manifest_items(manifest):
        planned_job = _planned_job(raw_item)
        if planned_job.dataset not in datasets:
            datasets[planned_job.dataset] = {}
            dataset_order.append(planned_job.dataset)
        stages = datasets[planned_job.dataset]
        if planned_job.stage in stages:
            raise ValueError(
                f"I360 stitch manifest duplicates {planned_job.stage} "
                f"for {planned_job.dataset}"
            )
        stages[planned_job.stage] = planned_job
    return _ordered_dataset_jobs(datasets, dataset_order=dataset_order)


def _manifest_items(manifest: Mapping[str, Any]) -> Sequence[Any]:
    """Read the manifest item list, rejecting a manifest that carries none.

    Raises:
        ValueError: If the manifest has no item list.
    """

    items = manifest.get("items")
    if not isinstance(items, Sequence) or isinstance(items, (str, bytes)):
        raise ValueError("I360 stitch manifest must contain a list of items")
    return items


def _planned_job(raw_item: Any) -> _PlannedI360StitchJob:
    """Project one manifest entry into a planned stitch job.

    Only Kubernetes Jobs are accepted, so a manifest holding another resource kind is
    refused rather than partially planned.

    Args:
        raw_item: One manifest entry.

    Returns:
        The planned job with its dataset and stage labels.

    Raises:
        ValueError: If the entry is not a Job, or lacks the metadata the plan needs.
    """

    if not isinstance(raw_item, Mapping) or raw_item.get("kind") != "Job":
        raise ValueError("I360 stitch manifest items must be Kubernetes Jobs")
    item = dict(raw_item)
    metadata = item.get("metadata")
    if not isinstance(metadata, Mapping):
        raise ValueError("I360 stitch Job is missing metadata")
    labels = metadata.get("labels")
    if not isinstance(labels, Mapping):
        raise ValueError("I360 stitch Job is missing labels")
    dataset = str(labels.get("ihv.cenic/dataset") or "")
    stage = str(labels.get("ihv.cenic/stage") or "")
    name = str(metadata.get("name") or "")
    namespace = str(metadata.get("namespace") or "")
    if not dataset or stage not in _I360_STITCH_STAGE_ORDER or not name or not namespace:
        raise ValueError("I360 stitch Job has invalid dataset, stage, name, or namespace")
    return _PlannedI360StitchJob(
        manifest=item,
        dataset=dataset,
        stage=stage,
        name=name,
        namespace=namespace,
    )


def _ordered_dataset_jobs(
    datasets: dict[str, dict[str, _PlannedI360StitchJob]],
    *,
    dataset_order: list[str],
) -> list[_PlannedI360StitchJob]:
    """Order every dataset's jobs by stage, requiring each dataset to be complete.

    A stage depends on the one before it, so a dataset missing a stage is refused
    rather than submitted with a gap.

    Args:
        datasets: Planned jobs keyed by dataset and then by stage.
        dataset_order: Datasets in submission order.

    Returns:
        Every job, ordered by dataset and then by stage.

    Raises:
        ValueError: If a dataset is missing a stage.
    """

    ordered: list[_PlannedI360StitchJob] = []
    for dataset in dataset_order:
        stages = datasets[dataset]
        missing = [stage for stage in _I360_STITCH_STAGE_ORDER if stage not in stages]
        if missing:
            raise ValueError(
                f"I360 stitch manifest is missing {', '.join(missing)} for {dataset}"
            )
        ordered.extend(stages[stage] for stage in _I360_STITCH_STAGE_ORDER)
    if not ordered:
        raise ValueError("I360 stitch manifest contains no Jobs")
    return ordered


def _i360_stitch_derivative_jobs(report: Mapping[str, Any]) -> list[dict[str, Any]]:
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
    for job in _i360_stitch_derivative_jobs(report):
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


def _summarize_i360_stitch_kubernetes_list(
    manifest: Mapping[str, Any],
) -> dict[str, Any]:
    """Return stable counts for an I360 stitching manifest.

    Args:
        manifest: Kubernetes ``List`` produced by this owner.

    Returns:
        Job, dataset, and per-stage counts suitable for CLI JSON output.
        Labels are extracted once per job. Empty dataset IDs do not count.
    """

    labels = [
        dict(item.get("metadata") or {}).get("labels", {})
        for item in manifest.get("items", [])
        if isinstance(item, Mapping)
    ]
    datasets = {str(item.get("ihv.cenic/dataset") or "") for item in labels}
    return {
        "by_stage": sorted_string_counts(item.get("ihv.cenic/stage") or "" for item in labels),
        "dataset_count": len({item for item in datasets if item}),
        "job_count": len(labels),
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
        "summary": _summarize_i360_stitch_kubernetes_list(manifest),
    }


def run_i360_stitch_jobs(
    manifest: Mapping[str, Any],
    *,
    kubectl_binary: str = "kubectl",
    wait_timeout: str = "25h",
    command_runner: Callable[..., Any] = subprocess.run,
) -> dict[str, Any]:
    """Create and wait for every I360 stage in source-to-publish order.

    ``kubectl create`` intentionally rejects an existing Job. Re-running a completed batch
    would otherwise let Kubernetes report immediate success without a new stitch operation.

    Args:
        manifest: Rendered Kubernetes ``List`` containing complete I360 stitch datasets.
        kubectl_binary: Kubectl executable used for Job creation and waits.
        wait_timeout: Per-Job Kubernetes completion timeout.
        command_runner: Subprocess-compatible callable used to execute kubectl.

    Returns:
        Stable counts and identities for all completed Jobs.

    Raises:
        ValueError: If the manifest or any dataset's three-stage contract is invalid.
        subprocess.CalledProcessError: If Job creation or completion waiting fails.
    """

    completed: list[dict[str, str]] = []
    for job in _plan_i360_stitch_jobs(manifest):
        command_runner(
            [kubectl_binary, "create", "-f", "-"],
            input=json.dumps(job.manifest, sort_keys=True),
            text=True,
            check=True,
        )
        command_runner(
            [
                kubectl_binary,
                "-n",
                job.namespace,
                "wait",
                "--for=condition=complete",
                f"--timeout={wait_timeout}",
                f"job/{job.name}",
            ],
            text=True,
            check=True,
        )
        completed.append({"name": job.name, "namespace": job.namespace, "stage": job.stage})
    return {"job_count": len(completed), "completed_jobs": completed}


__all__ = [
    "build_i360_stitch_kubernetes_list",
    "run_i360_stitch_jobs",
    "write_i360_stitch_kubernetes_list",
]
