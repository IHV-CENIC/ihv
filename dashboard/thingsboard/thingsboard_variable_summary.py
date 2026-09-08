"""Summarize ThingsBoard dashboard variables from direct traversal helpers."""

from __future__ import annotations

from typing import Any

from dashboard.thingsboard.thingsboard_entities import (
    entity_id_from_item as _entity_id_from_item,
)
from dashboard.thingsboard.thingsboard_variable_traversal import (
    collect_configuration_references as _collect_configuration_references,
)
from scripts.text_values import (
    sorted_unique_nonempty_strings as _sorted_unique_nonempty_strings,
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


def _referenced_alias_names(
    alias_ids: list[str],
    aliases: list[dict[str, Any]],
) -> list[str]:
    """Collect alias names actually referenced throughout a dashboard configuration.

    Args:
        alias_ids: Referenced IDs collected from the configuration.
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
    for alias_id in alias_ids:
        alias_name = alias_names_by_id.get(alias_id)
        if alias_name:
            referenced.append(alias_name)
    return _sorted_unique_nonempty_strings(referenced)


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
    references = _collect_configuration_references(configuration)
    return {
        "title": definition.get("title"),
        "id": _entity_id_from_item(definition),
        "toolbar": summarize_toolbar_settings(configuration),
        "aliases": aliases,
        "filters": summarize_filters(configuration),
        "referenced_aliases": _referenced_alias_names(references.alias_ids, aliases),
        "data_keys": references.data_keys,
        "widget_titles": references.widget_titles,
        "target_dashboard_ids": references.target_dashboard_ids,
    }
