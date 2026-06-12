"""Summary and Markdown helpers for ThingsBoard variable inventories."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from dashboard.thingsboard.thingsboard_inventory import dashboard_id_from_item


def walk_json(value: Any) -> list[Any]:
    """Flatten nested JSON-like values into a list of descendant nodes."""
    found: list[Any] = []
    if isinstance(value, dict):
        found.append(value)
        for child in value.values():
            found.extend(walk_json(child))
    elif isinstance(value, list):
        for child in value:
            found.extend(walk_json(child))
    return found


def unique_strings(values: list[str]) -> list[str]:
    """Return sorted unique non-empty strings."""
    return sorted({value for value in values if value})


def summarize_aliases(configuration: dict[str, Any]) -> list[dict[str, Any]]:
    """Summarize the entity aliases declared in one dashboard configuration."""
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
    """Return the sorted filter identifiers declared by a dashboard."""
    filters = configuration.get("filters")
    if not isinstance(filters, dict):
        return []
    return sorted(filters.keys())


def summarize_data_keys(configuration: dict[str, Any]) -> dict[str, list[str]]:
    """Collect timeseries, attribute, and function keys referenced in a dashboard."""
    timeseries: list[str] = []
    attributes: list[str] = []
    functions: list[str] = []
    for node in walk_json(configuration):
        if not isinstance(node, dict):
            continue
        data_keys = node.get("dataKeys")
        additional_data_keys = node.get("additionalDataKeys")
        for collection in (data_keys, additional_data_keys):
            if not isinstance(collection, list):
                continue
            for item in collection:
                if not isinstance(item, dict):
                    continue
                name = item.get("name")
                if not isinstance(name, str):
                    continue
                item_type = item.get("type")
                if item_type == "timeseries":
                    timeseries.append(name)
                elif item_type == "attribute":
                    attributes.append(name)
                elif item_type == "function":
                    functions.append(name)
                else:
                    timeseries.append(name)
    return {
        "timeseries": unique_strings(timeseries),
        "attributes": unique_strings(attributes),
        "functions": unique_strings(functions),
    }


def summarize_widget_titles(configuration: dict[str, Any]) -> list[str]:
    """Collect the distinct widget titles present in a dashboard configuration."""
    titles: list[str] = []
    for node in walk_json(configuration):
        if not isinstance(node, dict):
            continue
        title = node.get("title")
        if isinstance(title, str):
            titles.append(title)
    return unique_strings(titles)


def summarize_target_dashboards(configuration: dict[str, Any]) -> list[str]:
    """Collect linked target dashboard IDs referenced by navigation actions."""
    target_ids: list[str] = []
    for node in walk_json(configuration):
        if not isinstance(node, dict):
            continue
        target_dashboard_id = node.get("targetDashboardId")
        if isinstance(target_dashboard_id, str):
            target_ids.append(target_dashboard_id)
    return unique_strings(target_ids)


def summarize_alias_references(
    configuration: dict[str, Any],
    aliases: list[dict[str, Any]],
) -> list[str]:
    """Collect alias names actually referenced throughout the dashboard configuration."""
    alias_names_by_id = {
        alias["id"]: alias["alias"]
        for alias in aliases
        if isinstance(alias.get("id"), str) and isinstance(alias.get("alias"), str)
    }
    referenced: list[str] = []
    for node in walk_json(configuration):
        if not isinstance(node, dict):
            continue
        alias_id = node.get("entityAliasId")
        if isinstance(alias_id, str):
            alias_name = alias_names_by_id.get(alias_id)
            if alias_name:
                referenced.append(alias_name)
    return unique_strings(referenced)


def summarize_toolbar_settings(configuration: dict[str, Any]) -> dict[str, Any]:
    """Retain the small subset of toolbar settings relevant to manual review."""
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
    """Build the redacted summary for one ThingsBoard dashboard definition."""
    configuration = definition.get("configuration")
    if not isinstance(configuration, dict):
        configuration = {}
    aliases = summarize_aliases(configuration)
    return {
        "title": definition.get("title"),
        "id": dashboard_id_from_item(definition),
        "toolbar": summarize_toolbar_settings(configuration),
        "aliases": aliases,
        "filters": summarize_filters(configuration),
        "referenced_aliases": summarize_alias_references(configuration, aliases),
        "data_keys": summarize_data_keys(configuration),
        "widget_titles": summarize_widget_titles(configuration),
        "target_dashboard_ids": summarize_target_dashboards(configuration),
    }


def collect_global_values(dashboards: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Aggregate alias and data-key values across all summarized dashboards."""
    alias_names: list[str] = []
    timeseries: list[str] = []
    attributes: list[str] = []
    functions: list[str] = []
    for dashboard in dashboards:
        for alias in dashboard.get("aliases") or []:
            alias_name = alias.get("alias")
            if isinstance(alias_name, str):
                alias_names.append(alias_name)
        data_keys = dashboard.get("data_keys") or {}
        timeseries.extend(data_keys.get("timeseries") or [])
        attributes.extend(data_keys.get("attributes") or [])
        functions.extend(data_keys.get("functions") or [])
    return {
        "aliases": unique_strings(alias_names),
        "timeseries": unique_strings(timeseries),
        "attributes": unique_strings(attributes),
        "functions": unique_strings(functions),
    }


def render_markdown(inventory: dict[str, Any]) -> str:
    """Render the collected ThingsBoard variables inventory as Markdown."""
    lines: list[str] = []
    dashboard_title_by_id = {
        dashboard.get("id"): dashboard.get("title")
        for dashboard in inventory.get("dashboards", [])
        if isinstance(dashboard.get("id"), str) and isinstance(dashboard.get("title"), str)
    }
    lines.append("# ThingsBoard Variables")
    lines.append("")
    lines.append(f"- Base URL: `{inventory['base_url']}`")
    lines.append(f"- Auth mode used for inspection: `{inventory['auth_mode']}`")
    lines.append(f"- Dashboard count: `{inventory['dashboard_count']}`")
    lines.append("")
    lines.append("## Global Variables")
    lines.append("")
    global_values = inventory.get("global_values") or {}
    aliases = global_values.get("aliases") or []
    if aliases:
        lines.append("- Entity aliases: " + ", ".join(f"`{alias}`" for alias in aliases))
    timeseries = global_values.get("timeseries") or []
    if timeseries:
        lines.append("- Timeseries keys: " + ", ".join(f"`{name}`" for name in timeseries))
    attributes = global_values.get("attributes") or []
    if attributes:
        lines.append("- Attribute keys: " + ", ".join(f"`{name}`" for name in attributes))
    functions = global_values.get("functions") or []
    if functions:
        lines.append("- Function keys: " + ", ".join(f"`{name}`" for name in functions))
    lines.append("")
    lines.append("## Dashboard Inventory")
    lines.append("")
    for dashboard in inventory.get("dashboards", []):
        lines.append(f"### `{dashboard['title']}`")
        lines.append("")
        dashboard_id_value = dashboard.get("id") or "unknown"
        lines.append(f"- Dashboard ID: `{dashboard_id_value}`")
        toolbar = dashboard.get("toolbar") or {}
        if toolbar:
            toolbar_summary = ", ".join(
                f"`{key}`=`{value}`" for key, value in toolbar.items()
            )
            lines.append(f"- Toolbar/state: {toolbar_summary}")
        aliases = dashboard.get("aliases") or []
        if aliases:
            alias_names = ", ".join(
                f"`{alias['alias']}`" for alias in aliases if alias.get("alias")
            )
            lines.append(f"- Entity aliases ({len(aliases)}): {alias_names}")
        else:
            lines.append("- Entity aliases: none")
        referenced_aliases = dashboard.get("referenced_aliases") or []
        if referenced_aliases:
            lines.append(
                "- Referenced aliases: "
                + ", ".join(f"`{alias}`" for alias in referenced_aliases)
            )
        filters = dashboard.get("filters") or []
        if filters:
            lines.append("- Filters: " + ", ".join(f"`{name}`" for name in filters))
        data_keys = dashboard.get("data_keys") or {}
        timeseries = data_keys.get("timeseries") or []
        attributes = data_keys.get("attributes") or []
        functions = data_keys.get("functions") or []
        if timeseries:
            lines.append("- Timeseries keys: " + ", ".join(f"`{name}`" for name in timeseries))
        if attributes:
            lines.append("- Attribute keys: " + ", ".join(f"`{name}`" for name in attributes))
        if functions:
            lines.append("- Function keys: " + ", ".join(f"`{name}`" for name in functions))
        widget_titles = dashboard.get("widget_titles") or []
        if widget_titles:
            lines.append(
                "- Widget titles: " + ", ".join(f"`{title}`" for title in widget_titles)
            )
        target_dashboard_ids = dashboard.get("target_dashboard_ids") or []
        if target_dashboard_ids:
            rendered_targets: list[str] = []
            for target in target_dashboard_ids:
                title = dashboard_title_by_id.get(target)
                if title:
                    rendered_targets.append(f"`{title}` (`{target}`)")
                else:
                    rendered_targets.append(f"`{target}`")
            lines.append("- Target dashboard IDs: " + ", ".join(rendered_targets))
        lines.append("")

        if aliases:
            lines.append("#### Alias Details")
            lines.append("")
            for alias in aliases:
                alias_name = alias.get("alias") or "unknown"
                filter_type = alias.get("filter_type") or "unknown"
                entity_type = alias.get("entity_type") or "unknown"
                entity_id = alias.get("entity_id") or "unknown"
                lines.append(
                    f"- `{alias_name}`: filter=`{filter_type}`, "
                    f"entity_type=`{entity_type}`, entity_id=`{entity_id}`"
                )
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"
