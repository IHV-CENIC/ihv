"""Summarize ThingsBoard dashboard variables from direct traversal helpers."""

from __future__ import annotations

from typing import Any

from dashboard.thingsboard.thingsboard_dashboards import (
    dashboard_id_from_item as _dashboard_id_from_item,
)
from dashboard.thingsboard.thingsboard_variable_traversal import (
    DATA_KEY_SUMMARY_BUCKETS as _DATA_KEY_SUMMARY_BUCKETS,
)
from dashboard.thingsboard.thingsboard_variable_traversal import (
    collect_string_field_values as _collect_string_field_values,
)
from dashboard.thingsboard.thingsboard_variable_traversal import (
    data_key_summary_bucket as _data_key_summary_bucket,
)
from dashboard.thingsboard.thingsboard_variable_traversal import (
    empty_data_key_summary as _empty_data_key_summary,
)
from dashboard.thingsboard.thingsboard_variable_traversal import (
    iter_data_key_items as _iter_data_key_items,
)
from dashboard.thingsboard.thingsboard_variable_traversal import (
    iter_string_field_values as _iter_string_field_values,
)
from dashboard.thingsboard.thingsboard_variable_traversal import (
    unique_data_key_summary as _unique_data_key_summary,
)
from dashboard.thingsboard.thingsboard_variable_traversal import (
    unique_strings as _unique_strings,
)


def summarize_aliases(configuration: dict[str, Any]) -> list[dict[str, Any]]:
    """Summarize the entity aliases declared in one dashboard configuration.

    Args:
        configuration: Dashboard configuration payload to inspect.

    Returns:
        Redacted alias summaries in stable alias-ID order.
    """
    entity_aliases = configuration.get("entityAliases")
    if not isinstance(entity_aliases, dict):
        return []
    aliases: list[dict[str, Any]] = []
    for alias_id, payload in sorted(entity_aliases.items()):
        if not isinstance(payload, dict):
            continue
        filter_payload = payload.get("filter") or {}
        if not isinstance(filter_payload, dict):
            filter_payload = {}
        single_entity = filter_payload.get("singleEntity") or {}
        if not isinstance(single_entity, dict):
            single_entity = {}
        aliases.append(
            {
                "id": alias_id,
                "alias": payload.get("alias"),
                "filter_type": filter_payload.get("type"),
                "entity_type": single_entity.get("entityType"),
                "entity_id": single_entity.get("id"),
            }
        )
    return aliases


def summarize_filters(configuration: dict[str, Any]) -> list[str]:
    """Return the sorted filter identifiers declared by a dashboard.

    Args:
        configuration: Dashboard configuration payload to inspect.

    Returns:
        Filter identifiers in stable sorted order.
    """
    filters = configuration.get("filters")
    if not isinstance(filters, dict):
        return []
    return sorted(filters.keys())


def summarize_data_keys(configuration: dict[str, Any]) -> dict[str, list[str]]:
    """Collect timeseries, attribute, and function keys referenced in a dashboard.

    Args:
        configuration: Dashboard configuration payload to inspect.

    Returns:
        Sorted unique key names grouped into ``timeseries``, ``attributes``, and ``functions``.
    """
    collected = _empty_data_key_summary()
    for item in _iter_data_key_items(configuration):
        name = item.get("name")
        if not isinstance(name, str):
            continue
        collected[_data_key_summary_bucket(item.get("type"))].append(name)
    return _unique_data_key_summary(collected)


def summarize_widget_titles(configuration: dict[str, Any]) -> list[str]:
    """Collect the distinct widget titles present in a dashboard configuration.

    Args:
        configuration: Dashboard configuration payload to inspect.

    Returns:
        Distinct non-empty widget titles in stable sorted order.
    """
    return _collect_string_field_values(configuration, "title")


def summarize_target_dashboards(configuration: dict[str, Any]) -> list[str]:
    """Collect linked target dashboard IDs referenced by navigation actions.

    Args:
        configuration: Dashboard configuration payload to inspect.

    Returns:
        Distinct target dashboard IDs in stable sorted order.
    """
    return _collect_string_field_values(configuration, "targetDashboardId")


def summarize_alias_references(
    configuration: dict[str, Any],
    aliases: list[dict[str, Any]],
) -> list[str]:
    """Collect alias names actually referenced throughout a dashboard configuration.

    Args:
        configuration: Dashboard configuration payload to inspect.
        aliases: Redacted alias summaries returned by :func:`summarize_aliases`.

    Returns:
        Distinct referenced alias names in stable sorted order.
    """
    alias_names_by_id = {
        alias["id"]: alias["alias"]
        for alias in aliases
        if isinstance(alias.get("id"), str) and isinstance(alias.get("alias"), str)
    }
    referenced: list[str] = []
    for alias_id in _iter_string_field_values(configuration, "entityAliasId"):
        alias_name = alias_names_by_id.get(alias_id)
        if alias_name:
            referenced.append(alias_name)
    return _unique_strings(referenced)


def summarize_toolbar_settings(configuration: dict[str, Any]) -> dict[str, Any]:
    """Retain the toolbar settings relevant to manual review.

    Args:
        configuration: Dashboard configuration payload to inspect.

    Returns:
        Present review-relevant toolbar settings, or an empty mapping when absent.
    """
    settings = configuration.get("settings")
    if not isinstance(settings, dict):
        return {}
    keep_keys = [
        "stateControllerId",
        "showTitle",
        "showDashboardsSelect",
        "showEntitiesSelect",
        "showDashboardTimewindow",
        "showDashboardExport",
        "toolbarAlwaysOpen",
    ]
    return {key: settings.get(key) for key in keep_keys if key in settings}


def summarize_dashboard(definition: dict[str, Any]) -> dict[str, Any]:
    """Build the redacted summary for one ThingsBoard dashboard definition.

    Args:
        definition: Full dashboard definition returned by ThingsBoard.

    Returns:
        Dashboard metadata, aliases, references, and data keys safe for inventory output.
    """
    configuration = definition.get("configuration")
    if not isinstance(configuration, dict):
        configuration = {}
    aliases = summarize_aliases(configuration)
    return {
        "title": definition.get("title"),
        "id": _dashboard_id_from_item(definition),
        "toolbar": summarize_toolbar_settings(configuration),
        "aliases": aliases,
        "filters": summarize_filters(configuration),
        "referenced_aliases": summarize_alias_references(configuration, aliases),
        "data_keys": summarize_data_keys(configuration),
        "widget_titles": summarize_widget_titles(configuration),
        "target_dashboard_ids": summarize_target_dashboards(configuration),
    }


def collect_global_alias_names(dashboards: list[dict[str, Any]]) -> list[str]:
    """Collect sorted unique entity alias names from summarized dashboards.

    Args:
        dashboards: Dashboard summaries produced by :func:`summarize_dashboard`.

    Returns:
        Distinct non-empty alias display names used across all dashboards.
    """
    alias_names: list[str] = []
    for dashboard in dashboards:
        for alias in dashboard.get("aliases") or []:
            alias_name = alias.get("alias")
            if isinstance(alias_name, str):
                alias_names.append(alias_name)
    return _unique_strings(alias_names)


def collect_global_data_keys(dashboards: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Aggregate data-key summaries from summarized dashboards.

    Args:
        dashboards: Dashboard summaries produced by :func:`summarize_dashboard`.

    Returns:
        Sorted unique data-key names grouped by canonical summary bucket.
    """
    collected = _empty_data_key_summary()
    for dashboard in dashboards:
        data_keys = dashboard.get("data_keys") or {}
        for bucket in _DATA_KEY_SUMMARY_BUCKETS:
            collected[bucket].extend(data_keys.get(bucket) or [])
    return _unique_data_key_summary(collected)


def collect_global_values(dashboards: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Aggregate alias and data-key values across all summarized dashboards.

    Args:
        dashboards: Dashboard summaries produced by :func:`summarize_dashboard`.

    Returns:
        Stable global alias and canonical data-key bucket values.
    """
    return {
        "aliases": collect_global_alias_names(dashboards),
        **collect_global_data_keys(dashboards),
    }
