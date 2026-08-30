"""Normalize ThingsBoard entity identifiers and whole response items at client boundaries."""

from __future__ import annotations

from collections.abc import Mapping


def entity_id_from_value(raw_value: object) -> str | None:
    """Return a non-empty ID from a nested or flat ThingsBoard entity value.

    Args:
        raw_value: Flat identifier string or an entity object containing ``id``.

    Returns:
        The normalized identifier, or ``None`` when the value has no usable ID.
    """

    if isinstance(raw_value, dict):
        raw_value = raw_value.get("id")
    return raw_value if isinstance(raw_value, str) and raw_value else None


def entity_id_from_item(item: Mapping[str, object]) -> str | None:
    """Return the normalized identifier from a ThingsBoard entity response item.

    Args:
        item: Device, dashboard, widget, or other entity payload containing an ``id`` field.

    Returns:
        The normalized flat or nested identifier, or ``None`` when the item has no usable ID.
    """

    return entity_id_from_value(item.get("id"))


__all__ = ["entity_id_from_item", "entity_id_from_value"]
