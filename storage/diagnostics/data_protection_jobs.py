"""Report failed and late data-protection Jobs without sending any message.

The task workflow runs this read-only check. It lists the Jobs labeled
``app.kubernetes.io/part-of=ihv-data-protection`` through the Kubernetes API, which keeps the
labels that the cluster metrics do not export. The report names each failed Job and each active
Job that used most of its deadline, from a CronJob or a standalone run. With ``--log-dir``, the
check also saves the last log lines of their remaining Pods, because NRP removes finished Pods
within hours. It exits with status 1 when it finds a Job to review.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
import json
from pathlib import Path
from typing import Any

from common.io.subprocess_helpers import run_text_command
from common.values.time_helpers import parse_aware_rfc3339_utc
from k8s.jobs.kubectl_job_commands import run_kubectl_job_list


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


def findings(
    jobs: Sequence[dict[str, Any]], *, now: datetime, near_deadline: float
) -> list[dict[str, Any]]:
    """Return the findings for the given Jobs, sorted by Job name."""
    results = (classify(job, now=now, near_deadline=near_deadline) for job in jobs)
    return sorted((result for result in results if result), key=lambda result: result["name"])


def _save_logs(namespace: str, finding: dict[str, Any], log_dir: Path) -> list[str]:
    """Save the last log lines of each remaining Pod of one Job, and return the file paths."""
    pods = json.loads(
        run_text_command(
            [
                "kubectl",
                "-n",
                namespace,
                "get",
                "pods",
                "-l",
                f"batch.kubernetes.io/controller-uid={finding['uid']}",
                "-o",
                "json",
            ],
            check=True,
        ).stdout
    )["items"]
    saved = []
    for pod in pods:
        name = pod["metadata"]["name"]
        output = run_text_command(
            [
                "kubectl",
                "-n",
                namespace,
                "logs",
                name,
                "--all-containers",
                "--timestamps",
                f"--tail={LOG_LINES}",
            ],
            check=False,
        )
        path = log_dir / finding["uid"] / f"{name}.log"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(output.stdout, encoding="utf-8")
        saved.append(str(path))
    return saved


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
    parser.add_argument("--log-dir", type=Path, help="Save Pod log tails below this folder")
    args = parser.parse_args(argv)
    jobs = json.loads(run_kubectl_job_list(args.namespace, selector=LABEL, check=True).stdout)[
        "items"
    ]
    now = _now()
    results = findings(jobs, now=now, near_deadline=args.near_deadline)
    if args.log_dir is not None:
        for finding in results:
            finding["logs"] = _save_logs(args.namespace, finding, args.log_dir)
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
        print(
            f"{finding['state']} {finding['name']} owner={finding['owner']} at={finding['at']}"
        )
    print(f"Checked {len(jobs)} data-protection Jobs: {len(results)} to review.")
    return 1 if results else 0


if __name__ == "__main__":
    raise SystemExit(main())
