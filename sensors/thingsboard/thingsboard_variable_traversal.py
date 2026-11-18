"""Traverse nested ThingsBoard dashboard configuration values.

This direct owner normalizes the generic recursive JSON walk, string collection, and data-key
bucket handling used by dashboard-variable summaries. Dashboard-specific alias and reporting
logic stays private in :mod:`thingsboard_variables`.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from common.values.text_values import (
    sorted_unique_nonempty_strings as _sorted_unique_nonempty_strings,
)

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


@dataclass(frozen=True)
class ConfigurationReferences:
    """Retain sorted unique references collected from one configuration walk.

    Attributes:
        data_keys: Non-empty key names grouped by canonical summary bucket.
        alias_ids: Referenced entity alias IDs, without name resolution.
        widget_titles: Non-empty title fields found throughout the configuration.
        target_dashboard_ids: Non-empty navigation target IDs.
    """

    data_keys: dict[str, list[str]]
    alias_ids: list[str]
    widget_titles: list[str]
    target_dashboard_ids: list[str]


def collect_configuration_references(configuration: dict[str, Any]) -> ConfigurationReferences:
    """Collect data-key and string references in one depth-first configuration walk.

    Args:
        configuration: Dashboard configuration payload.

    Returns:
        Sorted unique references. Empty alias IDs are retained for name resolution; other
        empty strings are omitted. Whitespace-only strings are retained.
    """

    data_keys = empty_data_key_summary()
    strings: dict[str, list[str]] = {
        "entityAliasId": [],
        "title": [],
        "targetDashboardId": [],
    }
    for node in iter_json_objects(configuration):
        for field_name, values in strings.items():
            value = node.get(field_name)
            if isinstance(value, str):
                values.append(value)
        for field_name in DATA_KEY_COLLECTION_FIELDS:
            collection = node.get(field_name)
            if not isinstance(collection, list):
                continue
            for item in collection:
                if not isinstance(item, dict):
                    continue
                name = item.get("name")
                if isinstance(name, str):
                    data_keys[data_key_summary_bucket(item.get("type"))].append(name)
    return ConfigurationReferences(
        data_keys=unique_data_key_summary(data_keys),
        alias_ids=sorted(set(strings["entityAliasId"])),
        widget_titles=_sorted_unique_nonempty_strings(strings["title"]),
        target_dashboard_ids=_sorted_unique_nonempty_strings(strings["targetDashboardId"]),
    )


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

    return {
        bucket: _sorted_unique_nonempty_strings(values[bucket])
        for bucket in DATA_KEY_SUMMARY_BUCKETS
    }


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
    "ConfigurationReferences",
    "collect_configuration_references",
    "data_key_summary_bucket",
    "empty_data_key_summary",
    "iter_json_objects",
    "unique_data_key_summary",
]
