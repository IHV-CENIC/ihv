"""Normalize ThingsBoard entity identifiers at domain-client boundaries."""

from __future__ import annotations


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


__all__ = ["entity_id_from_value"]
