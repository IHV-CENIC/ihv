"""Report failed and late data-protection Jobs without sending any message.

The task workflow runs this read-only check. It lists the Jobs labeled
``app.kubernetes.io/part-of=ihv-data-protection`` through the Kubernetes API, which keeps the
labels that the cluster metrics do not export. The report names each failed Job and each active
Job that used most of its deadline, from a CronJob or a standalone run. With ``--log-dir``, the
check also saves the last log lines and status of the remaining Pods. It records errors from
the Pod and log reads, because NRP removes finished Pods within hours. It exits with status 1
when it finds a Job to review.

A failed Job of a CronJob gets ``recoveredBy`` when a later Job of the same CronJob completed
after the failure. Most failures of December 2026, such as lost cluster DNS, image pull
time-outs, and planned database restarts, passed on the next run, and the daily review checked
that by hand.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
import json
from pathlib import Path
from typing import Any

from common.io import kubectl
from common.values.time_helpers import parse_aware_rfc3339_utc


LABEL = "app.kubernetes.io/part-of=ihv-data-protection"
NEAR_DEADLINE = 0.8
LOG_LINES = 200


def _now() -> datetime:
    return datetime.now(UTC)


def classify(
    job: dict[str, Any], *, now: datetime, near_deadline: float
) -> dict[str, Any] | None:
    """Return a finding for a failed, late, or retried Job, else None.

    The ``at`` field gives the time to look at: the failure, the deadline of a late Job, or the
    end or start of a retried Job. A late Job also gives the count of its failed Pods.
    """
    metadata, spec, status = job["metadata"], job.get("spec", {}), job.get("status", {})
    owner = next(
        (ref["kind"] for ref in metadata.get("ownerReferences", []) if ref.get("controller")),
        "none",
    )
    finding: dict[str, Any] = {
        "name": metadata["name"],
        "uid": metadata["uid"],
        "owner": owner,
    }
    failed = next(
        (
            row
            for row in status.get("conditions", [])
            if row["type"] == "Failed" and row["status"] == "True"
        ),
        None,
    )
    if failed is not None:
        return finding | {
            "state": "failed",
            "reason": failed.get("reason", ""),
            "at": failed.get("lastTransitionTime", ""),
        }
    deadline = spec.get("activeDeadlineSeconds")
    started = status.get("startTime")
    failed_pods = status.get("failed", 0)
    if status.get("active") and not spec.get("suspend") and deadline and started:
        start = parse_aware_rfc3339_utc(started)
        used = (now - start).total_seconds() / deadline
        if used >= near_deadline:
            return finding | {
                "state": "near-deadline",
                "deadlineUsed": round(used, 3),
                "failedPods": failed_pods,
                "at": (start + timedelta(seconds=deadline)).isoformat(),
            }
    # A replacement Pod hides the failed one, and NRP removes that Pod within hours.
    if failed_pods:
        return finding | {
            "state": "retried",
            "failedPods": failed_pods,
            "at": status.get("completionTime") or started or "",
        }
    return None


def _cronjob(job: dict[str, Any]) -> str | None:
    """Return the name of the CronJob that controls a Job, or None."""
    return next(
        (
            ref["name"]
            for ref in job["metadata"].get("ownerReferences", [])
            if ref.get("controller") and ref.get("kind") == "CronJob"
        ),
        None,
    )


def _completed(job: dict[str, Any]) -> datetime | None:
    """Return the completion time of a Job that completed, or None."""
    status = job.get("status", {})
    done = any(
        row["type"] == "Complete" and row["status"] == "True"
        for row in status.get("conditions", [])
    )
    when = status.get("completionTime")
    return parse_aware_rfc3339_utc(when) if done and when else None


def recovery(
    job: dict[str, Any], jobs: Sequence[dict[str, Any]], at: str
) -> dict[str, str] | None:
    """Return the first later Job of the same CronJob that completed after ``at``, or None."""
    parent = _cronjob(job)
    if parent is None or not at:
        return None
    failed_at = parse_aware_rfc3339_utc(at)
    later = []
    for other in jobs:
        when = _completed(other) if _cronjob(other) == parent else None
        if when is not None and when > failed_at:
            later.append((when, other["metadata"]["name"]))
    if not later:
        return None
    when, name = min(later)
    return {"name": name, "at": when.isoformat()}


def findings(
    jobs: Sequence[dict[str, Any]], *, now: datetime, near_deadline: float
) -> list[dict[str, Any]]:
    """Return the findings for the given Jobs, sorted by Job name."""
    results = []
    for job in jobs:
        result = classify(job, now=now, near_deadline=near_deadline)
        if result is None:
            continue
        if result["state"] == "failed" and (later := recovery(job, jobs, result["at"])):
            result["recoveredBy"] = later
        results.append(result)
    return sorted(results, key=lambda result: result["name"])


def _save_pod_evidence(
    namespace: str, finding: dict[str, Any], log_dir: Path
) -> dict[str, Any]:
    """Keep Pod status and the log tails available when this Job was checked."""
    selector = f"batch.kubernetes.io/controller-uid={finding['uid']}"
    try:
        pods = kubectl.run_json(
            "get", "pods", "-l", selector, "-o", "json", namespace=namespace
        )["items"]
    except kubectl.KubectlError as error:
        return {"logs": [], "podListError": (error.stderr or "").strip() or str(error)}
    saved: list[str] = []
    statuses: list[dict[str, Any]] = []
    for pod in pods:
        metadata = pod["metadata"]
        name = metadata["name"]
        status = {
            "name": name,
            "uid": metadata.get("uid"),
            "node": pod.get("spec", {}).get("nodeName"),
            "status": pod.get("status", {}),
        }
        statuses.append(status)
        try:
            text = kubectl.run(
                "logs",
                name,
                "--all-containers",
                "--timestamps",
                f"--tail={LOG_LINES}",
                namespace=namespace,
            )
        except kubectl.KubectlError as error:
            text = error.stdout or ""
            status["logError"] = (error.stderr or "").strip() or str(error)
        if not text:
            continue
        path = log_dir / finding["uid"] / f"{name}.log"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        saved.append(str(path))
    return {"logs": saved, "pods": statuses}


def _fraction(value: str) -> float:
    number = float(value)
    if not 0 < number <= 1:
        raise argparse.ArgumentTypeError("The threshold must be above 0 and at most 1.")
    return number


def main(argv: Sequence[str] | None = None) -> int:
    """Write the JSON report, print one line per finding, and return 1 when findings exist."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--namespace", default="ihv-cenic")
    parser.add_argument("--near-deadline", type=_fraction, default=NEAR_DEADLINE)
    parser.add_argument("--output", type=Path, required=True, help="JSON report path")
    parser.add_argument(
        "--log-dir", type=Path, help="Save Pod logs and add Pod status to the report"
    )
    args = parser.parse_args(argv)
    jobs = kubectl.run_json(
        "get", "jobs", "-l", LABEL, "-o", "json", namespace=args.namespace
    )["items"]
    now = _now()
    results = findings(jobs, now=now, near_deadline=args.near_deadline)
    if args.log_dir is not None:
        for finding in results:
            finding.update(_save_pod_evidence(args.namespace, finding, args.log_dir))
    report = {
        "checkedAt": now.isoformat(),
        "namespace": args.namespace,
        "selector": LABEL,
        "jobs": len(jobs),
        "findings": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for finding in results:
        recovered = finding.get("recoveredBy")
        print(
            f"{finding['state']} {finding['name']} owner={finding['owner']} at={finding['at']}"
            + (f" recovered_by={recovered['name']}" if recovered else "")
        )
    recovered_count = sum("recoveredBy" in finding for finding in results)
    print(
        f"Checked {len(jobs)} data-protection Jobs: {len(results)} to review, "
        f"{recovered_count} of them failed and passed on a later run."
    )
    return 1 if results else 0


if __name__ == "__main__":
    raise SystemExit(main())
