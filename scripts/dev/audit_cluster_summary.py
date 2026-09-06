"""Pure summary and rendering helpers for the cluster audit CLI.

The command-line wrapper owns kubectl access. This module owns deterministic conversion from
Kubernetes API payloads into printable resource rows and tables. The direct time owner provides
timestamp normalization and age rendering without cluster access.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, cast

from scripts.dev import audit_cluster_time as _time_owner
from scripts.time_helpers import parse_rfc3339_utc


@dataclass(frozen=True)
class AuditRow:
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

        return _time_owner.format_timestamp(self.created_at)


def status_details(kind: str, item: dict[str, Any]) -> str:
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
        last_schedule = _time_owner.format_optional_timestamp(status.get("lastScheduleTime"))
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


def summarize_item(
    kind: str,
    item: dict[str, Any],
    *,
    now: datetime,
    threshold: timedelta,
) -> AuditRow:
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
    age = _time_owner.clamped_age(now=now, created_at=created_at)

    return AuditRow(
        name=name,
        details=status_details(kind, item),
        created_at=created_at,
        age_text=_time_owner.format_age(age),
        is_stale=age >= threshold,
    )


def render_section(title: str, rows: list[AuditRow]) -> str:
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


__all__ = [
    "AuditRow",
    "render_section",
    "status_details",
    "summarize_item",
]
