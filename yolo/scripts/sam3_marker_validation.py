"""Shared checks for SAM3 candidate marker data objects."""

from collections.abc import Mapping


def has_matching_data_object(marker: Mapping[str, object], objects: Mapping[str, int]) -> bool:
    """Require a named object whose size matches the marker byte count."""
    data_key = marker.get("data_key")
    return (
        isinstance(data_key, str)
        and data_key in objects
        and objects[data_key] == marker.get("data_bytes")
    )
