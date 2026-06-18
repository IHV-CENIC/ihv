"""Pure summary and rendering helpers for the cluster audit CLI.

The command-line wrapper owns kubectl access. This module owns deterministic conversion from
Kubernetes API payloads into printable rows so age math, resource-specific status text, stale
thresholds, and table formatting remain easy to test without cluster access.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, cast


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

        return self.created_at.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%MZ")


def parse_timestamp(value: str) -> datetime:
    """Parse an RFC 3339 Kubernetes timestamp into an aware UTC datetime.

    Args:
        value: Kubernetes timestamp string, typically ending in ``Z``.

    Returns:
        Parsed timestamp normalized to UTC.

    Raises:
        ValueError: If the timestamp cannot be parsed by ``datetime.fromisoformat`` after
            replacing the trailing ``Z`` marker.
    """

    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def format_age(age: timedelta) -> str:
    """Render a resource age using day/hour or hour/minute precision.

    Negative timedeltas are clamped to zero so future-dated resources do not print confusing
    negative ages.

    Args:
        age: Resource age relative to the audit time.

    Returns:
        ``<days>d <hours>h`` when at least one day old, ``<hours>h <minutes>m`` when at least
        one hour old, otherwise ``<minutes>m``.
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


def format_optional_timestamp(value: str | None) -> str:
    """Normalize an optional Kubernetes timestamp for inline detail rendering.

    Args:
        value: Optional Kubernetes timestamp.

    Returns:
        ``never`` when the value is absent, otherwise the UTC timestamp in
        ``YYYY-MM-DD HH:MMZ`` form.

    Raises:
        ValueError: If a non-empty timestamp cannot be parsed.
    """

    if not value:
        return "never"
    return parse_timestamp(value).strftime("%Y-%m-%d %H:%MZ")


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
        conditions = cast(list[dict[str, Any]], status.get("conditions") or [])
        for condition in reversed(conditions):
            if condition.get("status") == "True":
                condition_type = str(condition.get("type") or "")
                if condition_type:
                    return condition_type
        return (
            f"active={int(status.get('active') or 0)} "
            f"succeeded={int(status.get('succeeded') or 0)} "
            f"failed={int(status.get('failed') or 0)}"
        )

    if kind in {"deployments", "statefulsets"}:
        ready = int(status.get("readyReplicas") or 0)
        desired = int(spec.get("replicas") or status.get("replicas") or 0)
        return f"ready={ready}/{desired}"

    if kind == "cronjobs":
        schedule = str(spec.get("schedule") or "<unknown>")
        suspend = "suspended" if spec.get("suspend") else "active"
        last_schedule = format_optional_timestamp(status.get("lastScheduleTime"))
        return f"{schedule} | {suspend} | last={last_schedule}"

    raise ValueError(f"Unsupported resource kind: {kind}")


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

    created_at = parse_timestamp(created_raw)
    age = now - created_at
    if age < timedelta(0):
        age = timedelta(0)

    return AuditRow(
        name=name,
        details=status_details(kind, item),
        created_at=created_at,
        age_text=format_age(age),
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
    "format_age",
    "format_optional_timestamp",
    "parse_timestamp",
    "render_section",
    "status_details",
    "summarize_item",
]
