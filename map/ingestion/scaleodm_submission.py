"""Plan and persist ScaleODM execution reports for derivative jobs.

This module owns report-level idempotency, summary counts, and JSON persistence. Task-request
construction and NodeODM-compatible HTTP transport live in
:mod:`map.ingestion.scaleodm_client`.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from map.ingestion.scaleodm_client import ScaleODMClient as _ScaleODMClient
from map.ingestion.scaleodm_client import ScaleODMError as _ScaleODMError
from map.ingestion.scaleodm_client import (
    build_scaleodm_task_request as _build_scaleodm_task_request,
)
from scripts.json_helpers import write_json


def build_scaleodm_submission_report(
    report: Mapping[str, Any],
    *,
    client: _ScaleODMClient | None = None,
    apply: bool = False,
    submitted_at: str | None = None,
) -> dict[str, Any]:
    """Plan or submit all pending OpenDroneMap jobs in a derivative report.

    The default is a no-side-effect plan. Applying requires a client and only touches jobs
    whose planned tool is ``opendronemap``. Existing task IDs are preserved so rerunning an
    execution report does not submit duplicate workflows.

    Args:
        report: Derivative-planning report with candidate jobs.
        client: ScaleODM task client required when ``apply`` is true.
        apply: Whether to create tasks instead of writing a no-side-effect plan.
        submitted_at: Optional recorded task-submission timestamp for deterministic callers.

    Returns:
        Deep-copied report with per-job ScaleODM metadata and execution summary counts.

    Raises:
        ValueError: If applying without a ScaleODM client.
    """

    if apply and client is None:
        raise ValueError("an HTTP client is required when apply=True")

    result = copy.deepcopy(dict(report))
    jobs = [dict(job) for job in result.get("derivative_jobs", [])]
    counts = {
        "already_submitted_count": 0,
        "eligible_job_count": 0,
        "failed_count": 0,
        "planned_count": 0,
        "skipped_count": 0,
        "submitted_count": 0,
    }
    for job in jobs:
        if not _is_scaleodm_job(job):
            continue
        counts["eligible_job_count"] += 1
        metadata = dict(job.get("scaleodm") or {})
        if metadata.get("task_id"):
            counts["already_submitted_count"] += 1
            metadata.setdefault("backend", "scaleodm")
            metadata.setdefault("status", "submitted")
            job["scaleodm"] = metadata
            continue

        try:
            task = _build_scaleodm_task_request(job)
        except (KeyError, TypeError, ValueError) as exc:
            metadata.update(
                {
                    "backend": "scaleodm",
                    "error": str(exc),
                    "status": "failed",
                }
            )
            counts["failed_count"] += 1
            job["scaleodm"] = metadata
            continue

        metadata.update(
            {
                "backend": "scaleodm",
                "request": task.payload(),
                "status": "planned" if not apply else "submitting",
            }
        )
        if not apply:
            counts["planned_count"] += 1
            job["scaleodm"] = metadata
            continue

        try:
            response = client.create_task(task)  # type: ignore[union-attr]
        except _ScaleODMError as exc:
            metadata.update({"error": str(exc), "status": "failed"})
            counts["failed_count"] += 1
        else:
            metadata.update(
                {
                    "api_url": client.base_url,  # type: ignore[union-attr]
                    "status": "submitted",
                    "submitted_at": submitted_at or _utc_now(),
                    "task_id": response["uuid"],
                }
            )
            counts["submitted_count"] += 1
        job["scaleodm"] = metadata

    result["derivative_jobs"] = jobs
    summary = dict(result.get("summary") or {})
    summary["scaleodm_execution"] = {
        "apply": apply,
        "backend": "scaleodm",
        **counts,
    }
    result["summary"] = summary
    return result


def write_scaleodm_submission_report(
    report_path: str | Path,
    output_path: str | Path,
    *,
    scaleodm_url: str | None = None,
    apply: bool = False,
) -> dict[str, Any]:
    """Read, plan or submit, and write a ScaleODM execution report.

    Args:
        report_path: Input derivative-planning report JSON path.
        output_path: Destination ScaleODM execution report JSON path.
        scaleodm_url: Service URL required for task creation when ``apply`` is true.
        apply: Whether to create tasks instead of emitting only a plan.

    Returns:
        Written execution report payload.
    """

    report = json.loads(Path(report_path).read_text(encoding="utf-8"))
    client = _ScaleODMClient(scaleodm_url) if apply and scaleodm_url else None
    result = build_scaleodm_submission_report(report, client=client, apply=apply)
    write_json(Path(output_path), result, create_parents=True, sort_keys=True)
    return result


def _is_scaleodm_job(job: Mapping[str, Any]) -> bool:
    """Return whether a derivative row is an OpenDroneMap submission."""

    return (
        job.get("product_name") == "odm"
        and job.get("required_tool") == "opendronemap"
        and job.get("status", "planned") == "planned"
    )


def _utc_now() -> str:
    """Return a UTC timestamp suitable for an execution report."""

    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


__all__ = [
    "build_scaleodm_submission_report",
    "write_scaleodm_submission_report",
]
