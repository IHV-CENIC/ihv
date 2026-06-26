"""Render stable scalar and JSON cell values for UgCS route summaries."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from typing import Any

from GIS.scripts.coordinate_parsing import format_decimal


def selected_mapping(value: Any, fields: Sequence[str]) -> dict[str, Any]:
    """Return selected scalar fields from a mapping.

    Args:
        value: Mapping to read, usually a UgCS route, vehicle profile, or parameter payload.
        fields: Field names to preserve when their value is present.

    Returns:
        A compact JSON-safe mapping containing only requested non-null fields.
    """

    if not isinstance(value, Mapping):
        return {}
    return {
        field: clean_value(value.get(field))
        for field in fields
        if value.get(field) is not None
    }


def clean_mapping(value: Any) -> dict[str, Any]:
    """Return JSON-serializable scalar values from one mapping."""

    if not isinstance(value, Mapping):
        return {}
    return {str(key): clean_value(item) for key, item in value.items() if item is not None}


def clean_actions(actions: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Return compact action payloads for CSV JSON cells."""

    return [clean_mapping(action) for action in actions]


def clean_value(value: Any) -> Any:
    """Return a compact JSON-safe scalar value."""

    if isinstance(value, float):
        return decimal_text(value)
    if isinstance(value, (str, int, bool)) or value is None:
        return value
    return str(value)


def joined_counts(counts: Mapping[str, int]) -> str:
    """Render counts as sorted ``name:count`` pairs."""

    return "; ".join(f"{name}:{count}" for name, count in sorted(counts.items()))


def joined_unique(values: Sequence[str]) -> str:
    """Render sorted unique non-empty values."""

    return "; ".join(sorted({value for value in values if value}))


def json_cell(value: Any) -> str:
    """Render compact JSON for one CSV cell."""

    if value in ({}, [], None):
        return ""
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def timestamp_cell(value: Any) -> str:
    """Render a UgCS millisecond epoch value as UTC ISO-8601."""

    number = _float_or_none(value)
    if number is None:
        return ""
    return (
        datetime.fromtimestamp(number / 1000, tz=timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def scalar_cell(value: Any) -> str:
    """Render one route-summary scalar CSV value."""

    if value is None:
        return ""
    if isinstance(value, float):
        return decimal_text(value)
    return str(value)


def decimal_text(value: float) -> str:
    """Render a compact decimal string."""

    return format_decimal(value)


def text_cell(value: Any) -> str:
    """Return stripped text for CSV cells and matching keys."""

    return str(value).strip() if value is not None else ""


def _float_or_none(value: Any) -> float | None:
    """Return a float when possible."""

    try:
        return float(value)
    except (TypeError, ValueError):
        return None


__all__ = [
    "clean_actions",
    "clean_mapping",
    "clean_value",
    "decimal_text",
    "joined_counts",
    "joined_unique",
    "json_cell",
    "scalar_cell",
    "selected_mapping",
    "text_cell",
    "timestamp_cell",
]
