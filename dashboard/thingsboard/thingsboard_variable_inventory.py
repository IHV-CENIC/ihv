"""Aggregate redacted dashboard summaries into fleet-wide variable inventory values."""

from __future__ import annotations

from typing import Any

from dashboard.thingsboard.thingsboard_variable_traversal import (
    DATA_KEY_SUMMARY_BUCKETS as _DATA_KEY_SUMMARY_BUCKETS,
)
from dashboard.thingsboard.thingsboard_variable_traversal import (
    empty_data_key_summary as _empty_data_key_summary,
)
from dashboard.thingsboard.thingsboard_variable_traversal import (
    unique_data_key_summary as _unique_data_key_summary,
)
from scripts.text_values import (
    sorted_unique_nonempty_strings as _sorted_unique_nonempty_strings,
)


def collect_global_values(dashboards: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Aggregate alias and data-key values across summarized dashboards.

    Args:
        dashboards: Redacted dashboard summaries from the direct summary owner.

    Returns:
        Stable global alias and canonical data-key bucket values.
    """
    return {
        "aliases": _collect_alias_names(dashboards),
        **_collect_data_keys(dashboards),
    }


def _collect_alias_names(dashboards: list[dict[str, Any]]) -> list[str]:
    """Collect sorted unique entity alias names from summarized dashboards."""
    alias_names: list[str] = []
    for dashboard in dashboards:
        for alias in dashboard.get("aliases") or []:
            alias_name = alias.get("alias")
            if isinstance(alias_name, str):
                alias_names.append(alias_name)
    return _sorted_unique_nonempty_strings(alias_names)


def _collect_data_keys(dashboards: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Collect canonical data-key buckets from summarized dashboards."""
    collected = _empty_data_key_summary()
    for dashboard in dashboards:
        data_keys = dashboard.get("data_keys") or {}
        for bucket in _DATA_KEY_SUMMARY_BUCKETS:
            collected[bucket].extend(data_keys.get(bucket) or [])
    return _unique_data_key_summary(collected)


__all__ = ["collect_global_values"]
