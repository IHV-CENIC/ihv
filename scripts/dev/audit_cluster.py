#!/usr/bin/env python3
"""Audit Kubernetes resources in a namespace and flag stale entries.

The helper queries common workload resources via ``kubectl``, computes each object's age from
its creation timestamp, and marks resources older than a configurable threshold so cluster
hygiene checks do not require a sequence of ad-hoc ``kubectl get`` calls.

Examples:
    python3 scripts/dev/audit_cluster.py
    python3 scripts/dev/audit_cluster.py --namespace ihv-cenic --threshold-days 7
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any, cast

try:
    from scripts.dev.direct_script_bootstrap import bootstrap_repo_root
except ModuleNotFoundError:  # Direct execution from scripts/dev.
    from direct_script_bootstrap import bootstrap_repo_root

bootstrap_repo_root()

from scripts.subprocess_bootstrap import (  # noqa: E402
    bootstrap_repo_paths,
    load_run_text_command,
)

if TYPE_CHECKING:
    from scripts.dev.audit_cluster_summary import AuditRow


RESOURCE_ORDER = ("pods", "jobs", "deployments", "cronjobs", "statefulsets")
RESOURCE_TITLES = {
    "pods": "PODS",
    "jobs": "JOBS",
    "deployments": "DEPLOYMENTS",
    "cronjobs": "CRONJOBS",
    "statefulsets": "STATEFULSETS",
}


bootstrap_repo_paths()
from scripts.dev.audit_cluster_summary import summarize_item, render_section  # noqa: E402

run_text_command = load_run_text_command()


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments for the cluster audit CLI.

    Returns:
        The populated argparse namespace for the audit command.
    """

    parser = argparse.ArgumentParser(
        description="Audit common Kubernetes workload resources and flag stale entries."
    )
    parser.add_argument(
        "--namespace",
        default="ihv-cenic",
        help="Kubernetes namespace to inspect (default: ihv-cenic)",
    )
    parser.add_argument(
        "--threshold-days",
        type=float,
        default=3.0,
        help="Age threshold in days used to mark resources as OLD (default: 3)",
    )
    parser.add_argument(
        "--kind",
        action="append",
        choices=RESOURCE_ORDER,
        default=None,
        help=(
            "Specific resource kind to inspect (repeatable). Defaults to all supported kinds."
        ),
    )
    return parser.parse_args()


def fetch_items(namespace: str, kind: str) -> list[dict[str, Any]]:
    """Fetch one supported resource kind from Kubernetes.

    Args:
        namespace: Namespace to inspect.
        kind: Resource kind to fetch.

    Returns:
        The decoded list of Kubernetes API objects for the requested kind.
    """

    result = run_text_command(
        ["kubectl", "-n", namespace, "get", kind, "-o", "json"],
        check=True,
    )
    payload = json.loads(result.stdout)
    items = payload.get("items") or []
    if not isinstance(items, list):
        raise ValueError(f"kubectl returned malformed items payload for {kind}")
    return [cast(dict[str, Any], item) for item in items if isinstance(item, dict)]


def main() -> int:
    """Run the cluster audit CLI and print per-kind tables.

    Returns:
        ``0`` after printing the audit report, or a non-zero code when kubectl access fails.
    """

    args = parse_args()
    kinds = list(dict.fromkeys(args.kind or RESOURCE_ORDER))
    threshold = timedelta(days=args.threshold_days)
    now = datetime.now(timezone.utc)

    try:
        sections: list[str] = []
        stale_count = 0
        for kind in kinds:
            rows: list[AuditRow] = [
                summarize_item(
                    kind,
                    item,
                    now=now,
                    threshold=threshold,
                )
                for item in fetch_items(args.namespace, kind)
            ]
            rows.sort(key=lambda row: row.created_at)
            stale_count += sum(row.is_stale for row in rows)
            sections.append(render_section(RESOURCE_TITLES[kind], rows))
    except FileNotFoundError as exc:
        sys.stderr.write(f"{exc}\n")
        return 1
    except json.JSONDecodeError as exc:
        sys.stderr.write(f"kubectl returned invalid JSON: {exc}\n")
        return 1
    except ValueError as exc:
        sys.stderr.write(f"{exc}\n")
        return 1
    except subprocess.CalledProcessError as exc:
        if exc.stderr:
            sys.stderr.write(exc.stderr)
        elif exc.stdout:
            sys.stderr.write(exc.stdout)
        return exc.returncode

    for index, section in enumerate(sections):
        if index:
            print()
        print(section)

    print()
    print(
        f"Stale resources older than {args.threshold_days:g}d: {stale_count} "
        f"(namespace: {args.namespace})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
