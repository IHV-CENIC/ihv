"""Normalize routine UTC timestamps shared by operational workflows."""

from __future__ import annotations

from datetime import datetime, timezone


def utc_now_iso() -> str:
    """Return the current UTC time as an ISO-8601 string with a ``Z`` suffix."""

    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def parse_rfc3339_utc(value: str) -> datetime:
    """Parse an ISO-8601/RFC3339 timestamp and normalize it to aware UTC.

    Args:
        value: Timestamp text, including the common RFC3339 ``Z`` form.

    Returns:
        Timezone-aware UTC timestamp.

    Raises:
        ValueError: If :meth:`datetime.fromisoformat` rejects the timestamp.
    """

    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


__all__ = ["parse_rfc3339_utc", "utc_now_iso"]
