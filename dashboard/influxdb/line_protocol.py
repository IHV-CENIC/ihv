"""Render shared InfluxDB line-protocol series components.

Recovery and replay commands use this module to apply one escaping contract to measurement
names, tag keys, and tag values before adding their command-specific fields and timestamps.
"""

from __future__ import annotations

from collections.abc import Mapping


def escape_measurement(value: str) -> str:
    """Escape a measurement name for InfluxDB line protocol.

    Args:
        value: Unescaped measurement name.

    Returns:
        Measurement text with backslashes, commas, and spaces escaped.
    """

    return value.replace("\\", "\\\\").replace(",", "\\,").replace(" ", "\\ ")


def escape_tag(value: str) -> str:
    """Escape a tag key or value for InfluxDB line protocol.

    Args:
        value: Unescaped tag key or value.

    Returns:
        Tag text with backslashes, commas, equals signs, and spaces escaped.
    """

    return (
        value.replace("\\", "\\\\").replace(",", "\\,").replace("=", "\\=").replace(" ", "\\ ")
    )


def render_tags(tags: Mapping[str, str]) -> str:
    """Render an ordered mapping as escaped line-protocol tags.

    Mapping iteration order is retained so callers can preserve their established line output.

    Args:
        tags: Tag keys and values in the required output order.

    Returns:
        Comma-separated ``key=value`` tag assignments.
    """

    return ",".join(f"{escape_tag(key)}={escape_tag(value)}" for key, value in tags.items())
