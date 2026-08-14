"""Normalize Kubernetes timestamps and resource ages for cluster audits."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone


def parse_timestamp(value: str) -> datetime:
    """Parse an RFC 3339 Kubernetes timestamp into an aware UTC datetime.

    Args:
        value: Kubernetes timestamp string, typically ending in ``Z``.

    Returns:
        Parsed timestamp normalized to UTC.

    Raises:
        ValueError: If ``datetime.fromisoformat`` cannot parse the timestamp.
    """
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def clamped_age(*, now: datetime, created_at: datetime) -> timedelta:
    """Return a resource age with future timestamps clamped to zero.

    Args:
        now: Audit time.
        created_at: Normalized resource creation time.

    Returns:
        Nonnegative resource age.
    """
    return max(now - created_at, timedelta(0))


def format_timestamp(value: datetime) -> str:
    """Render an aware timestamp in the cluster-audit UTC format.

    Args:
        value: Timestamp to normalize and display.

    Returns:
        Timestamp formatted as ``YYYY-MM-DD HH:MMZ``.
    """
    return value.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%MZ")


def format_age(age: timedelta) -> str:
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


def format_optional_timestamp(value: str | None) -> str:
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
    return format_timestamp(parse_timestamp(value))


__all__ = [
    "clamped_age",
    "format_age",
    "format_optional_timestamp",
    "format_timestamp",
    "parse_timestamp",
]
