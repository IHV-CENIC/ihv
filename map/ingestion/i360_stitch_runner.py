"""Create and wait for I360 stitch Jobs one resource stage at a time."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable, Mapping, Sequence
from typing import Any

I360_STITCH_STAGE_ORDER = ("source-download", "media-sdk-stitch", "publish")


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
    """

    completed: list[dict[str, str]] = []
    for job in ordered_i360_stitch_jobs(manifest):
        metadata = dict(job["metadata"])
        labels = dict(metadata["labels"])
        name = str(metadata["name"])
        namespace = str(metadata["namespace"])
        stage = str(labels["ihv.cenic/stage"])
        command_runner(
            [kubectl_binary, "create", "-f", "-"],
            input=json.dumps(job, sort_keys=True),
            text=True,
            check=True,
        )
        command_runner(
            [
                kubectl_binary,
                "-n",
                namespace,
                "wait",
                "--for=condition=complete",
                f"--timeout={wait_timeout}",
                f"job/{name}",
            ],
            text=True,
            check=True,
        )
        completed.append({"name": name, "namespace": namespace, "stage": stage})
    return {"job_count": len(completed), "completed_jobs": completed}


def ordered_i360_stitch_jobs(manifest: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Validate and order a rendered manifest by dataset and execution stage."""

    items = manifest.get("items")
    if not isinstance(items, Sequence) or isinstance(items, (str, bytes)):
        raise ValueError("I360 stitch manifest must contain a list of items")

    datasets: dict[str, dict[str, dict[str, Any]]] = {}
    dataset_order: list[str] = []
    for raw_item in items:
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
        if dataset not in datasets:
            datasets[dataset] = {}
            dataset_order.append(dataset)
        if stage in datasets[dataset]:
            raise ValueError(f"I360 stitch manifest duplicates {stage} for {dataset}")
        datasets[dataset][stage] = item

    ordered: list[dict[str, Any]] = []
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


__all__ = ["I360_STITCH_STAGE_ORDER", "ordered_i360_stitch_jobs", "run_i360_stitch_jobs"]
