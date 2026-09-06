"""Validate and order Kubernetes Jobs for serial I360 stitch execution."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

I360_STITCH_STAGE_ORDER = ("source-download", "media-sdk-stitch", "publish")


@dataclass(frozen=True)
class PlannedI360StitchJob:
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


def plan_i360_stitch_jobs(manifest: Mapping[str, Any]) -> list[PlannedI360StitchJob]:
    """Validate and order a rendered manifest by dataset and execution stage.

    Args:
        manifest: Kubernetes ``List`` payload containing rendered I360 stitch Jobs.

    Returns:
        Validated Jobs grouped by first-seen dataset and ordered by required stage.

    Raises:
        ValueError: If the manifest or any dataset's three-stage contract is invalid.
    """

    datasets: dict[str, dict[str, PlannedI360StitchJob]] = {}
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


def _planned_job(raw_item: Any) -> PlannedI360StitchJob:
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
    if not dataset or stage not in I360_STITCH_STAGE_ORDER or not name or not namespace:
        raise ValueError("I360 stitch Job has invalid dataset, stage, name, or namespace")
    return PlannedI360StitchJob(
        manifest=item,
        dataset=dataset,
        stage=stage,
        name=name,
        namespace=namespace,
    )


def _ordered_dataset_jobs(
    datasets: dict[str, dict[str, PlannedI360StitchJob]],
    *,
    dataset_order: list[str],
) -> list[PlannedI360StitchJob]:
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

    ordered: list[PlannedI360StitchJob] = []
    for dataset in dataset_order:
        stages = datasets[dataset]
        missing = [stage for stage in I360_STITCH_STAGE_ORDER if stage not in stages]
        if missing:
            raise ValueError(
                f"I360 stitch manifest is missing {', '.join(missing)} for {dataset}"
            )
        ordered.extend(stages[stage] for stage in I360_STITCH_STAGE_ORDER)
    if not ordered:
        raise ValueError("I360 stitch manifest contains no Jobs")
    return ordered


__all__ = [
    "I360_STITCH_STAGE_ORDER",
    "PlannedI360StitchJob",
    "plan_i360_stitch_jobs",
]
