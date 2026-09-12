"""Choose the weekly content audit in the backup Mac's Pacific nightly schedule."""

from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo


def full_audit_due(now: datetime | None = None) -> bool:
    """Select Sunday, including the 02:00 slot after Saturday night.

    Args:
        now: A timezone-aware launch instant. Defaults to the current UTC time.

    Returns:
        Whether this launch belongs to Sunday in America/Los_Angeles.

    Raises:
        ValueError: If an explicit instant has no timezone.
    """
    instant = now if now is not None else datetime.now(timezone.utc)
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError("The launch timestamp must include a timezone.")
    return instant.astimezone(ZoneInfo("America/Los_Angeles")).weekday() == 6


if __name__ == "__main__":
    print(int(full_audit_due()))
