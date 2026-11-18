"""Shared helpers for normalizing and inspecting SE0X KMZ device labels."""

from __future__ import annotations

import re

from common.values.text_values import collapsed_text as _collapsed_text

SE0X_NAME_RE = re.compile(r"^(SE0X-LS-\d+)(?:\s+(?:SENSOR|SOIL)\s*([1-4]))?$", re.IGNORECASE)


def normalize_kmz_name(name: str) -> str:
    """Normalize KMZ placemark names into the preferred SE0X sensor format."""
    cleaned = _collapsed_text(name)
    match = SE0X_NAME_RE.fullmatch(cleaned)
    if match is None:
        return cleaned
    device_name = match.group(1)
    sensor_index = match.group(2)
    if sensor_index is None:
        return device_name
    return f"{device_name} Sensor {sensor_index}"


def se0x_parent_name(name: str) -> str | None:
    """Return the SE0X parent device name for a parent or child sensor label."""
    match = SE0X_NAME_RE.fullmatch(_collapsed_text(name))
    if match is None:
        return None
    return match.group(1)


def se0x_sensor_number(name: str) -> int | None:
    """Extract the SE0X child sensor number from a normalized device name."""
    normalized = normalize_kmz_name(name)
    match = re.fullmatch(r"(SE0X-LS-\d+)\s+Sensor\s+([1-4])", normalized, re.IGNORECASE)
    if match is None:
        return None
    return int(match.group(2))
