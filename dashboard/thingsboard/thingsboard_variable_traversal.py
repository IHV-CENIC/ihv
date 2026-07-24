"""Traverse nested ThingsBoard dashboard configuration values.

This direct owner normalizes the generic recursive JSON walk, string collection, and data-key
bucket handling used by dashboard-variable summaries. Dashboard-specific alias and reporting
logic remains in :mod:`thingsboard_variable_summary`.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

DATA_KEY_COLLECTION_FIELDS = ("dataKeys", "additionalDataKeys")
DATA_KEY_SUMMARY_BUCKETS = ("timeseries", "attributes", "functions")
DATA_KEY_TYPE_BUCKET = {
    "timeseries": "timeseries",
    "attribute": "attributes",
    "function": "functions",
}


def iter_json_objects(value: Any) -> Iterator[dict[str, Any]]:
    """Yield object-shaped descendants from a nested JSON-like value.

    Args:
        value: Root JSON-like value to inspect.

    Yields:
        Dictionaries found in depth-first order, including ``value`` when object-shaped.
    """

    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from iter_json_objects(child)
    elif isinstance(value, list):
        for child in value:
            yield from iter_json_objects(child)


def unique_strings(values: list[str]) -> list[str]:
    """Return sorted unique non-empty strings from a collection.

    Args:
        values: String values to normalize.

    Returns:
        Distinct non-empty strings in stable sorted order.
    """

    return sorted({value for value in values if value})


def iter_data_key_items(configuration: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """Yield data-key objects from standard dashboard key lists.

    Args:
        configuration: Dashboard configuration payload to inspect.

    Yields:
        Object-shaped entries from nested ``dataKeys`` and ``additionalDataKeys`` lists.
    """

    for node in iter_json_objects(configuration):
        for field_name in DATA_KEY_COLLECTION_FIELDS:
            collection = node.get(field_name)
            if isinstance(collection, list):
                yield from (item for item in collection if isinstance(item, dict))


def iter_string_field_values(
    configuration: dict[str, Any],
    field_name: str,
) -> Iterator[str]:
    """Yield string values for one field across a dashboard configuration.

    Args:
        configuration: Dashboard configuration payload to inspect.
        field_name: JSON object field name to collect.

    Yields:
        String values from object-shaped descendants containing ``field_name``.
    """

    for node in iter_json_objects(configuration):
        value = node.get(field_name)
        if isinstance(value, str):
            yield value


def collect_string_field_values(
    configuration: dict[str, Any],
    field_name: str,
) -> list[str]:
    """Collect sorted unique string values for one dashboard JSON field.

    Args:
        configuration: Dashboard configuration payload to inspect.
        field_name: JSON object field name to collect.

    Returns:
        Distinct non-empty strings in stable sorted order.
    """

    return unique_strings(list(iter_string_field_values(configuration, field_name)))


def empty_data_key_summary() -> dict[str, list[str]]:
    """Return an empty data-key summary keyed by canonical bucket names."""

    return {bucket: [] for bucket in DATA_KEY_SUMMARY_BUCKETS}


def unique_data_key_summary(values: dict[str, list[str]]) -> dict[str, list[str]]:
    """Sort and deduplicate values for each canonical data-key bucket.

    Args:
        values: Mutable data-key values keyed by names in ``DATA_KEY_SUMMARY_BUCKETS``.

    Returns:
        Distinct non-empty data-key values for every canonical bucket.
    """

    return {bucket: unique_strings(values[bucket]) for bucket in DATA_KEY_SUMMARY_BUCKETS}


def data_key_summary_bucket(item_type: Any) -> str:
    """Return the canonical summary bucket for one ThingsBoard data-key type.

    Missing and unknown types are telemetry keys because dashboard exports commonly omit the
    ordinary timeseries ``type`` value.

    Args:
        item_type: Raw ``type`` value from one ThingsBoard data-key entry.

    Returns:
        One canonical data-key summary bucket name.
    """

    if isinstance(item_type, str):
        return DATA_KEY_TYPE_BUCKET.get(item_type, "timeseries")
    return "timeseries"


__all__ = [
    "DATA_KEY_COLLECTION_FIELDS",
    "DATA_KEY_SUMMARY_BUCKETS",
    "DATA_KEY_TYPE_BUCKET",
    "collect_string_field_values",
    "data_key_summary_bucket",
    "empty_data_key_summary",
    "iter_data_key_items",
    "iter_json_objects",
    "iter_string_field_values",
    "unique_data_key_summary",
    "unique_strings",
]
