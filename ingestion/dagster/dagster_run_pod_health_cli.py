"""Render Dagster run-pod health from Kubernetes JSON payload files.

The health-check ConfigMap mounts this command beside
``dagster_run_pod_health.py`` so it can import the dependency-free analysis
owner without relying on the repository package layout.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ingestion.dagster.dagster_run_pod_health import health_problems
else:
    from dagster_run_pod_health import health_problems


def _mapping_items(path: Path) -> list[Mapping[str, Any]]:
    """Load object-shaped items from one Kubernetes list payload.

    Args:
        path: JSON file containing a Kubernetes list object.

    Returns:
        Object-shaped entries from ``items``; malformed entry shapes are ignored.
    """
    payload = json.loads(path.read_text(encoding="utf-8"))
    items: Any = payload.get("items") if isinstance(payload, Mapping) else []
    return [item for item in items if isinstance(item, Mapping)]


def _check(arguments: argparse.Namespace) -> int:
    """Evaluate pod and event payload files and render the probe result.

    Args:
        arguments: Parsed payload paths, pending-age bound, and timestamps.

    Returns:
        Zero when no problems are found, or one after rendering problems.
    """
    raw_now_epoch = str(arguments.now_epoch)
    if raw_now_epoch:
        now = datetime.fromtimestamp(int(raw_now_epoch), tz=timezone.utc)
    else:
        now = datetime.now(timezone.utc)
    check_timestamp = str(arguments.check_timestamp)
    if not check_timestamp:
        check_timestamp = now.isoformat().replace("+00:00", "Z")
    pods = _mapping_items(arguments.pods_path)
    events = _mapping_items(arguments.events_path)
    problems = health_problems(
        pods,
        events=events,
        now=now,
        max_pending_seconds=int(arguments.max_pending_seconds),
    )
    if problems:
        print(
            f"Dagster run pod health check found {len(problems)} issue(s) "
            f"at {check_timestamp}:",
            file=sys.stderr,
        )
        for problem in problems:
            print(f"- {problem}", file=sys.stderr)
        return 1
    print(
        f"Checked {len(pods)} Dagster run pod(s) at {check_timestamp}; "
        "no launcher pod health issues found."
    )
    return 0


def _build_argument_parser() -> argparse.ArgumentParser:
    """Build the dependency-free run-pod health command-line parser.

    Returns:
        Parser for the pod payload, event payload, age bound, and timestamps.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pods_path", type=Path)
    parser.add_argument("events_path", type=Path)
    parser.add_argument("max_pending_seconds")
    parser.add_argument("now_epoch")
    parser.add_argument("check_timestamp")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Evaluate Kubernetes pod and Warning-event payload files.

    Args:
        argv: Optional command arguments excluding the executable name.

    Returns:
        Process exit status: zero for a healthy pod set, one when health
        problems are found, and argparse's status for invalid input.
    """
    arguments = _build_argument_parser().parse_args(argv)
    return _check(arguments)


if __name__ == "__main__":
    raise SystemExit(main())
