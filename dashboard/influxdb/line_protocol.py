"""Render shared InfluxDB line-protocol components and complete scalar records.

Recovery and replay commands use this module to apply one escaping contract to measurement
names, tag keys, and tag values before adding their command-specific fields and timestamps.
"""

from __future__ import annotations

from collections.abc import Mapping
import json
import math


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


def render_field_value(value: object) -> str:
    """Render one supported Python scalar as an Influx line-protocol field value.

    Args:
        value: Boolean, integer, finite float, or string field value.

    Returns:
        Type-preserving line-protocol scalar text.

    Raises:
        ValueError: If a float is non-finite or the value type is unsupported.
    """

    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return f"{value}i"
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("InfluxDB fields must be finite")
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    raise ValueError(f"Unsupported InfluxDB field type: {type(value).__name__}")


def render_line(
    measurement: str,
    tags: Mapping[str, str],
    fields: Mapping[str, object],
    timestamp: int,
) -> str:
    """Render one record with sorted tags and fields and escaped names.

    Args:
        measurement: Unescaped measurement name.
        tags: Series identity tags, sorted by key for stable output.
        fields: Scalar fields, sorted by key for stable output.
        timestamp: Observation time in the write endpoint's precision. No conversion
            is applied, so callers retain millisecond or nanosecond timestamps.

    Returns:
        One line without a trailing newline.

    Raises:
        ValueError: If a field value is unsupported or a float is non-finite.
    """

    series = escape_measurement(measurement)
    if tags:
        series += "," + render_tags(dict(sorted(tags.items())))
    rendered_fields = ",".join(
        f"{escape_tag(key)}={render_field_value(value)}"
        for key, value in sorted(fields.items())
    )
    return f"{series} {rendered_fields} {timestamp}"


__all__ = [
    "escape_measurement",
    "escape_tag",
    "render_field_value",
    "render_line",
    "render_tags",
]
