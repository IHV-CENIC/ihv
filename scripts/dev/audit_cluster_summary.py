"""Pure summary and rendering helpers for the cluster audit CLI."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, cast


@dataclass(frozen=True)
class AuditRow:
    """Rendered audit data for one Kubernetes resource."""

    name: str
    details: str
    created_at: datetime
    age_text: str
    is_stale: bool

    @property
    def created_text(self) -> str:
        """Return the normalized UTC creation timestamp used in CLI output."""

        return self.created_at.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%MZ")


def parse_timestamp(value: str) -> datetime:
    """Parse an RFC 3339 Kubernetes timestamp into an aware UTC datetime."""

    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(
        timezone.utc
    )


def format_age(age: timedelta) -> str:
    """Render a resource age using day/hour or hour/minute precision."""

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
    """Normalize an optional Kubernetes timestamp for inline detail rendering."""

    if not value:
        return "never"
    return parse_timestamp(value).strftime("%Y-%m-%d %H:%MZ")


def status_details(kind: str, item: dict[str, Any]) -> str:
    """Build the details column for one Kubernetes resource."""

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
    """Summarize one Kubernetes API object for CLI rendering."""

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
    """Render one resource section as a text table."""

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
