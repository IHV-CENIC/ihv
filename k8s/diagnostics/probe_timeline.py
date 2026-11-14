"""Capture aligned probe and resource timelines without changing tenant workloads."""

from __future__ import annotations

import argparse
import datetime
import json
import math
from pathlib import Path
import time
from typing import Any

from k8s.diagnostics import prometheus_query

_SCOPE = (
    'namespace=~"ihv-cenic|nrp-thingsboard",'
    'pod=~"cvat-backend-server-.+|thingsboard-native-kafka-2"'
)
_PROBE_LABELS = "namespace, pod, pod_uid, container, probe_type"
_CONTAINER_LABELS = "namespace, pod, container"


def queries() -> dict[str, str]:
    """Preserve probe identity while collapsing duplicate scrapes for each signal.

    Returns:
        Named PromQL expressions for counters, resources, readiness and database evidence.
    """
    containers = _SCOPE + ',container!="",container!="POD",image!=""'
    return {
        "probe_failures": (
            f'max by ({_PROBE_LABELS}) (prober_probe_total{{{_SCOPE},result="failed"}})'
        ),
        "probe_attempts": (
            f"sum by ({_PROBE_LABELS}) (max by ({_PROBE_LABELS}, result) "
            f"(prober_probe_total{{{_SCOPE}}}))"
        ),
        "cpu_usage": (
            f"max by ({_CONTAINER_LABELS}) "
            f"(rate(container_cpu_usage_seconds_total{{{containers}}}[5m]))"
        ),
        "cpu_throttle": (
            f"max by ({_CONTAINER_LABELS}) "
            f"(rate(container_cpu_cfs_throttled_periods_total{{{containers}}}[5m])) / "
            f"max by ({_CONTAINER_LABELS}) "
            f"(rate(container_cpu_cfs_periods_total{{{containers}}}[5m]))"
        ),
        "memory_working_set": (
            f"max by ({_CONTAINER_LABELS}) "
            f"(container_memory_working_set_bytes{{{containers}}})"
        ),
        "restarts": (
            f"max by ({_CONTAINER_LABELS}) "
            f"(kube_pod_container_status_restarts_total{{{_SCOPE}}})"
        ),
        "ready": (
            f"min by ({_CONTAINER_LABELS}) (kube_pod_container_status_ready{{{_SCOPE}}})"
        ),
        "database_primary_up": (
            'max by (namespace, pod) (pg_up{namespace="ihv-cenic",pod=~"cvat-postgresql.*"})'
        ),
        "database_errors": (
            "max by (namespace, pod) "
            '(cnpg_last_error{namespace="ihv-cenic",'
            'service=~"cvat-postgres-(east|pacific)-metrics"})'
        ),
        "database_recovery": (
            "max by (namespace, pod) "
            '(cnpg_pg_replication_in_recovery{namespace="ihv-cenic",'
            'service=~"cvat-postgres-(east|pacific)-metrics"})'
        ),
    }


def _coverage(path: Path) -> dict[str, Any]:
    """Count valid range samples without interpreting missing telemetry as success."""
    payload = json.loads(path.read_text())
    data = payload["data"]
    if payload["status"] != "success" or data["resultType"] != "matrix":
        raise ValueError("Expected a successful Prometheus range response")
    series = data["result"]
    finite = sum(
        math.isfinite(float(value)) for row in series for _stamp, value in row["values"]
    )
    samples = sum(len(row["values"]) for row in series)
    return {
        "coverage": (
            "present"
            if finite == samples and samples
            else "partial"
            if finite
            else "nonfinite"
            if samples
            else "absent"
        ),
        "series": len(series),
        "samples": samples,
        "finite_samples": finite,
    }


def main(argv: list[str] | None = None) -> int:
    """Save one bounded timeline with separate read failures and telemetry gaps.

    Args:
        argv: Optional command arguments. The output directory must not exist.

    Returns:
        Zero when all queries complete, or one when any query fails.
        Neither result proves health.

    Raises:
        FileExistsError: The output directory already exists.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--end", type=int, default=int(time.time()), help="UTC Unix seconds")
    parser.add_argument("--minutes", type=int, default=30, help="Window from 1 to 120 minutes")
    args = parser.parse_args(argv)
    if not 1 <= args.minutes <= 120 or args.end < args.minutes * 60:
        parser.error("Use a positive end timestamp and a window from 1 to 120 minutes")
    start = args.end - args.minutes * 60
    args.output.mkdir(parents=True, exist_ok=False)
    report: dict[str, Any] = {
        "start": start,
        "end": args.end,
        "step_seconds": 30,
        "collection_complete": True,
        "cause": "undetermined",
        "workload_changes": False,
        "queries": {},
        "telemetry_gaps": [],
    }
    for name, expression in queries().items():
        path = args.output / (name + ".json")
        result: dict[str, Any] = {"query": expression, "output": path.name}
        try:
            status = prometheus_query.main(
                [
                    "--query",
                    expression,
                    "--output",
                    str(path),
                    "--start",
                    str(start),
                    "--end",
                    str(args.end),
                    "--step",
                    "30",
                    "--timeout",
                    "20",
                ]
            )
            if status != 0:
                raise RuntimeError("Prometheus query did not complete")
            result.update(_coverage(path))
            if result["coverage"] != "present":
                report["telemetry_gaps"].append(name)
        except Exception as error:
            result.update(coverage="read-failed", error_type=type(error).__name__)
            report["collection_complete"] = False
            report["telemetry_gaps"].append(name)
        report["queries"][name] = result
    report["observed_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    (args.output / "manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    print(
        json.dumps(
            {key: report[key] for key in ["collection_complete", "cause", "telemetry_gaps"]}
        )
    )
    return 0 if report["collection_complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
