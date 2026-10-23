#!/usr/bin/env python3
"""Audit Kubernetes resources in a namespace and flag stale entries.

The helper queries common workload resources via ``kubectl``, computes each object's age from
its creation timestamp, and marks resources older than a configurable threshold so cluster
hygiene checks use one complete report. Time normalization, status projection, and table
rendering stay private to this command. Kubectl runs through the shared subprocess adapter.

Examples:
    PYTHONPATH=mcp/src python3 -m k8s.dev.audit_cluster
    PYTHONPATH=mcp/src python3 -m k8s.dev.audit_cluster \
        --namespace ihv-cenic --threshold-days 7
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, cast

from ihv.subprocess_helpers import run_text_command
from common.time_helpers import parse_rfc3339_utc


RESOURCE_TITLES = {
    "pods": "PODS",
    "jobs": "JOBS",
    "deployments": "DEPLOYMENTS",
    "cronjobs": "CRONJOBS",
    "statefulsets": "STATEFULSETS",
}
RESOURCE_ORDER = tuple(RESOURCE_TITLES)


def _format_timestamp(value: datetime) -> str:
    """Render an aware timestamp in the cluster-audit UTC format.

    Args:
        value: Timestamp to normalize and display.

    Returns:
        Timestamp formatted as ``YYYY-MM-DD HH:MMZ``.
    """
    return value.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%MZ")


def _format_age(age: timedelta) -> str:
    """Render a resource age using day/hour or hour/minute precision.

    Args:
        age: Resource age relative to the audit time.

    Returns:
        ``<days>d <hours>h`` when at least one day old, ``<hours>h <minutes>m`` when at least
        one hour old, otherwise ``<minutes>m``. Negative values are rendered as zero minutes.
    """
    total_seconds = max(int(age.total_seconds()), 0)
    days, remainder = divmod(total_seconds, 24 * 3600)
    hours, remainder = divmod(remainder, 3600)
    minutes, _ = divmod(remainder, 60)
    if days:
        return f"{days}d {hours}h"
    if hours:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"


def _format_optional_timestamp(value: str | None) -> str:
    """Normalize an optional Kubernetes timestamp for inline details.

    Args:
        value: Optional Kubernetes timestamp.

    Returns:
        ``never`` when absent, otherwise the normalized cluster-audit UTC format.

    Raises:
        ValueError: If a non-empty timestamp cannot be parsed.
    """
    if not value:
        return "never"
    return _format_timestamp(parse_rfc3339_utc(value))


@dataclass(frozen=True)
class _AuditRow:
    """Rendered audit data for one Kubernetes resource.

    Attributes:
        name: Kubernetes metadata name, or the caller-provided placeholder for unnamed objects.
        details: Resource-specific status text shown in the table details column.
        created_at: Parsed creation timestamp as an aware datetime.
        age_text: Human-readable age string, such as ``4d 0h`` or ``10h 0m``.
        is_stale: Whether the row age meets or exceeds the configured stale threshold.
    """

    name: str
    details: str
    created_at: datetime
    age_text: str
    is_stale: bool

    @property
    def created_text(self) -> str:
        """Return the normalized UTC creation timestamp used in CLI output.

        Returns:
            Timestamp formatted as ``YYYY-MM-DD HH:MMZ``.
        """

        return _format_timestamp(self.created_at)


def _status_details(kind: str, item: dict[str, Any]) -> str:
    """Build the details column for one Kubernetes resource.

    Args:
        kind: Supported resource kind: ``pods``, ``jobs``, ``deployments``, ``cronjobs``, or
            ``statefulsets``.
        item: Kubernetes API object for the resource.

    Returns:
        Compact status text for the audit table details column.

    Raises:
        ValueError: If ``kind`` is not one of the supported resource kinds.
    """

    spec = cast(dict[str, Any], item.get("spec") or {})
    status = cast(dict[str, Any], item.get("status") or {})

    if kind == "pods":
        return str(status.get("phase") or "Unknown")

    if kind == "jobs":
        return _job_details(status)

    if kind in {"deployments", "statefulsets"}:
        ready = int(status.get("readyReplicas") or 0)
        desired = int(spec.get("replicas") or status.get("replicas") or 0)
        return f"ready={ready}/{desired}"

    if kind == "cronjobs":
        schedule = str(spec.get("schedule") or "<unknown>")
        suspend = "suspended" if spec.get("suspend") else "active"
        last_schedule = _format_optional_timestamp(status.get("lastScheduleTime"))
        return f"{schedule} | {suspend} | last={last_schedule}"

    raise ValueError(f"Unsupported resource kind: {kind}")


def _job_details(status: dict[str, Any]) -> str:
    """Describe one Job by its outcome, or by its pod counts while it still runs.

    A finished Job records its outcome as a condition, and the most recent true one is
    the answer. A Job still running has no true condition, so its pod counts describe
    it instead. A condition with no type is skipped, because it names no outcome.

    Args:
        status: Job status block from the Kubernetes API object.

    Returns:
        The outcome condition type, or the active, succeeded, and failed counts.
    """

    conditions = cast(list[dict[str, Any]], status.get("conditions") or [])
    for condition in reversed(conditions):
        condition_type = str(condition.get("type") or "")
        if condition.get("status") == "True" and condition_type:
            return condition_type
    return (
        f"active={int(status.get('active') or 0)} "
        f"succeeded={int(status.get('succeeded') or 0)} "
        f"failed={int(status.get('failed') or 0)}"
    )


def _summarize_item(
    kind: str,
    item: dict[str, Any],
    *,
    now: datetime,
    threshold: timedelta,
) -> _AuditRow:
    """Summarize one Kubernetes API object for CLI rendering.

    Args:
        kind: Supported resource kind used to choose status detail formatting.
        item: Kubernetes API object containing ``metadata.creationTimestamp``.
        now: Audit time used for age calculation.
        threshold: Minimum age that marks the row as stale.

    Returns:
        A frozen row object containing display-ready name, detail, created time, age, and stale
        marker.

    Raises:
        ValueError: If the resource lacks ``metadata.creationTimestamp`` or the kind is
            unsupported.
    """

    metadata = cast(dict[str, Any], item.get("metadata") or {})
    name = str(metadata.get("name") or "<unnamed>")
    created_raw = str(metadata.get("creationTimestamp") or "")
    if not created_raw:
        raise ValueError(f"Resource {name} is missing metadata.creationTimestamp")

    created_at = parse_rfc3339_utc(created_raw)
    age = max(now - created_at, timedelta(0))

    return _AuditRow(
        name=name,
        details=_status_details(kind, item),
        created_at=created_at,
        age_text=_format_age(age),
        is_stale=age >= threshold,
    )


def _render_section(title: str, rows: list[_AuditRow]) -> str:
    """Render one resource section as a text table.

    Args:
        title: Section title printed above the table.
        rows: Audit rows to render in their caller-provided order.

    Returns:
        A text section with a header, aligned columns, and an ``OLD`` marker column. Empty row
        sets render as ``(none)``.
    """

    lines = [f"=== {title} ==="]
    if not rows:
        lines.append("(none)")
        return "\n".join(lines)

    name_width = max(len("NAME"), *(len(row.name) for row in rows))
    details_width = max(len("DETAILS"), *(len(row.details) for row in rows))
    age_width = max(len("AGE"), *(len(row.age_text) for row in rows))

    lines.append(
        f"{'NAME':<{name_width}}  "
        f"{'DETAILS':<{details_width}}  "
        f"{'CREATED':<17}  "
        f"{'AGE':>{age_width}}  OLD"
    )
    for row in rows:
        old_marker = "yes" if row.is_stale else ""
        lines.append(
            f"{row.name:<{name_width}}  "
            f"{row.details:<{details_width}}  "
            f"{row.created_text:<17}  "
            f"{row.age_text:>{age_width}}  "
            f"{old_marker}"
        )
    return "\n".join(lines)


def _parse_args() -> argparse.Namespace:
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


def _fetch_items(namespace: str, kind: str) -> list[dict[str, Any]]:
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

    args = _parse_args()
    kinds = list(dict.fromkeys(args.kind or RESOURCE_ORDER))
    threshold = timedelta(days=args.threshold_days)
    now = datetime.now(timezone.utc)

    try:
        sections: list[str] = []
        stale_count = 0
        for kind in kinds:
            rows: list[_AuditRow] = [
                _summarize_item(
                    kind,
                    item,
                    now=now,
                    threshold=threshold,
                )
                for item in _fetch_items(args.namespace, kind)
            ]
            rows.sort(key=lambda row: row.created_at)
            stale_count += sum(row.is_stale for row in rows)
            sections.append(_render_section(RESOURCE_TITLES[kind], rows))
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
