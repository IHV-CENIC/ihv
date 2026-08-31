"""Normalize routine UTC timestamps shared by operational workflows."""

from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Literal


_RFC3339_NS_PATTERN = re.compile(
    r"^(?P<prefix>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})"
    r"(?:\.(?P<fraction>\d{1,9}))?(?P<zone>Z|[+-]\d{2}:\d{2})$"
)
_IsoTimespec = Literal[
    "auto",
    "hours",
    "minutes",
    "seconds",
    "milliseconds",
    "microseconds",
]


def format_aware_rfc3339(value: datetime, *, timespec: _IsoTimespec = "auto") -> str:
    """Render one timezone-aware datetime as RFC 3339 text.

    Args:
        value: Timezone-aware datetime whose offset should be preserved.
        timespec: Precision forwarded to :meth:`datetime.isoformat`.

    Returns:
        Timestamp text using ``Z`` for UTC and the original numeric offset otherwise.

    Raises:
        ValueError: If ``value`` has no timezone.
    """

    if value.tzinfo is None:
        raise ValueError("timestamps must include a timezone")
    return value.isoformat(timespec=timespec).replace("+00:00", "Z")


def format_file_mtime_utc(mtime_seconds: float) -> str:
    """Render a filesystem modification time as the persisted UTC ISO value.

    MCP index records and sorter inventories historically store UTC with the explicit
    ``+00:00`` offset. This helper preserves that byte-level contract while centralizing the
    POSIX-seconds conversion.

    Args:
        mtime_seconds: POSIX modification time in seconds since the epoch.

    Returns:
        Timezone-aware UTC timestamp with the explicit ``+00:00`` offset.
    """

    return datetime.fromtimestamp(mtime_seconds, tz=timezone.utc).isoformat()


def utc_now_iso(*, timespec: _IsoTimespec = "auto") -> str:
    """Return the current UTC time as an ISO-8601 string with a ``Z`` suffix.

    Args:
        timespec: Precision forwarded to :meth:`datetime.isoformat`. The default retains
            available microseconds; durable human-facing events may request whole seconds.

    Returns:
        The current aware UTC timestamp with the requested precision.
    """

    return format_aware_rfc3339(datetime.now(timezone.utc), timespec=timespec)


def utc_now_iso_offset(*, timespec: _IsoTimespec = "auto") -> str:
    """Return the current UTC time with an explicit ``+00:00`` offset.

    MCP index state and sorter reports historically persist the offset form rather than the
    equivalent RFC 3339 ``Z`` designator. This owner keeps those byte-level contracts distinct
    from :func:`utc_now_iso`.

    Args:
        timespec: Precision forwarded to :meth:`datetime.isoformat`. The default retains
            available microseconds; durable manifest events may request whole seconds.

    Returns:
        The current aware UTC timestamp using the requested precision and explicit zero-offset
        suffix.
    """

    return datetime.now(timezone.utc).isoformat(timespec=timespec)


def utc_now_compact() -> str:
    """Return the current UTC time in filename-safe ``YYYYMMDDTHHMMSSZ`` form."""

    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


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


def parse_rfc3339_ns(value: str) -> tuple[datetime, int]:
    """Parse a timezone-qualified RFC 3339 timestamp without losing nanoseconds.

    The returned :class:`datetime` retains Python's microsecond precision while
    the integer preserves the complete fractional identity used by event stores.

    Args:
        value: Timestamp with a ``Z`` suffix or explicit numeric UTC offset.

    Returns:
        A timezone-aware UTC datetime and its Unix timestamp in nanoseconds.

    Raises:
        ValueError: If the timestamp is not timezone-qualified RFC 3339 text or
            contains more than nine fractional digits.

    Examples:
        >>> parsed, timestamp_ns = parse_rfc3339_ns(
        ...     "2026-08-20T06:01:02.123456789Z"
        ... )
        >>> parsed.microsecond, timestamp_ns
        (123456, 1787205662123456789)
    """

    match = _RFC3339_NS_PATTERN.fullmatch(value)
    if match is None:
        raise ValueError(f"invalid RFC 3339 timestamp: {value!r}")
    fraction = (match.group("fraction") or "").ljust(9, "0")
    zone = match.group("zone")
    zone_text = "+00:00" if zone == "Z" else zone
    parsed = datetime.fromisoformat(f"{match.group('prefix')}.{fraction[:6]}{zone_text}")
    utc = parsed.astimezone(timezone.utc)
    return utc, int(utc.timestamp()) * 1_000_000_000 + int(fraction)


def parse_aware_rfc3339_utc(value: str) -> datetime:
    """Parse a timezone-qualified ISO-8601/RFC3339 timestamp as aware UTC.

    Args:
        value: Timestamp text with a ``Z`` suffix or explicit numeric UTC offset.

    Returns:
        Timezone-aware UTC timestamp.

    Raises:
        ValueError: If the timestamp is invalid or lacks timezone information.
    """

    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamps must include a timezone")
    return parsed.astimezone(timezone.utc)


def rfc3339_timestamp_ms(value: str) -> int:
    """Convert a timezone-qualified RFC 3339 timestamp to Unix milliseconds.

    Args:
        value: Timestamp text with a ``Z`` suffix or explicit numeric UTC offset.

    Returns:
        Unix timestamp in whole milliseconds.

    Raises:
        ValueError: If the timestamp is invalid or lacks timezone information.
    """

    return int(parse_aware_rfc3339_utc(value).timestamp() * 1_000)


def format_unix_timestamp_ms(
    value: int | float,
    *,
    timespec: _IsoTimespec = "milliseconds",
) -> str:
    """Render a Unix-millisecond timestamp as RFC 3339 UTC text.

    Args:
        value: Unix timestamp in milliseconds. Fractional values are accepted when a source
            carries sub-millisecond precision.
        timespec: Precision forwarded to :meth:`datetime.isoformat`. The default preserves
            an explicit millisecond field for timestamp-window and report boundaries.

    Returns:
        UTC timestamp text with the requested precision and a ``Z`` suffix.
    """

    return format_aware_rfc3339(
        datetime.fromtimestamp(value / 1_000, timezone.utc), timespec=timespec
    )


__all__ = [
    "format_aware_rfc3339",
    "format_file_mtime_utc",
    "format_unix_timestamp_ms",
    "parse_aware_rfc3339_utc",
    "parse_rfc3339_ns",
    "parse_rfc3339_utc",
    "rfc3339_timestamp_ms",
    "utc_now_compact",
    "utc_now_iso",
    "utc_now_iso_offset",
]
