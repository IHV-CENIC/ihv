"""Summary and Markdown helpers for ThingsBoard variable inventories."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

if __package__ in {None, ""}:
    from direct_script_bootstrap import bootstrap_repo_root

    bootstrap_repo_root()

from dashboard.thingsboard.thingsboard_inventory import dashboard_id_from_item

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
        Dictionaries found in depth-first order, including ``value`` itself when it is
        object-shaped.
    """
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from iter_json_objects(child)
    elif isinstance(value, list):
        for child in value:
            yield from iter_json_objects(child)


def unique_strings(values: list[str]) -> list[str]:
    """Return sorted unique non-empty strings."""
    return sorted({value for value in values if value})


def backtick_list(values: list[Any]) -> str:
    """Render Markdown inline-code values as a comma-delimited list.

    Args:
        values: Values to render inside Markdown backticks.

    Returns:
        A comma-delimited Markdown fragment preserving input order.
    """
    return ", ".join(f"`{value}`" for value in values)


def append_backtick_list_line(lines: list[str], label: str, values: list[Any]) -> None:
    """Append a Markdown bullet for a non-empty inline-code value list.

    Args:
        lines: Mutable Markdown output lines.
        label: Human-readable field label shown before the value list.
        values: Values to render. Empty lists are intentionally omitted.
    """
    if values:
        lines.append(f"- {label}: {backtick_list(values)}")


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


def iter_data_key_items(configuration: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """Yield ThingsBoard data-key entries from standard dashboard key lists.

    Args:
        configuration: Dashboard configuration payload to inspect.

    Yields:
        Object-shaped entries from ``dataKeys`` and ``additionalDataKeys`` lists throughout the
        nested dashboard configuration.
    """
    for node in iter_json_objects(configuration):
        for field_name in DATA_KEY_COLLECTION_FIELDS:
            collection = node.get(field_name)
            if not isinstance(collection, list):
                continue
            for item in collection:
                if isinstance(item, dict):
                    yield item


def iter_string_field_values(
    configuration: dict[str, Any],
    field_name: str,
) -> Iterator[str]:
    """Yield string values for a field across a nested dashboard configuration.

    Args:
        configuration: Dashboard configuration payload to inspect.
        field_name: JSON object field name to collect.

    Yields:
        String values from every object-shaped descendant containing ``field_name``.
    """
    for node in iter_json_objects(configuration):
        value = node.get(field_name)
        if isinstance(value, str):
            yield value


def collect_string_field_values(configuration: dict[str, Any], field_name: str) -> list[str]:
    """Collect sorted unique string values for one dashboard JSON field.

    Args:
        configuration: Dashboard configuration payload to inspect.
        field_name: JSON object field name to collect.

    Returns:
        Distinct non-empty strings in stable sorted order.
    """
    return unique_strings(list(iter_string_field_values(configuration, field_name)))


def empty_data_key_summary() -> dict[str, list[str]]:
    """Return an empty ThingsBoard data-key summary keyed by canonical bucket names."""
    return {bucket: [] for bucket in DATA_KEY_SUMMARY_BUCKETS}


def unique_data_key_summary(values: dict[str, list[str]]) -> dict[str, list[str]]:
    """Return sorted unique data-key values for each canonical summary bucket.

    Args:
        values: Mutable data-key values keyed by names from ``DATA_KEY_SUMMARY_BUCKETS``.

    Returns:
        Distinct non-empty data-key values for every canonical bucket.
    """
    return {bucket: unique_strings(values[bucket]) for bucket in DATA_KEY_SUMMARY_BUCKETS}


def data_key_summary_bucket(item_type: Any) -> str:
    """Return the summary bucket name for one ThingsBoard data-key type.

    Unknown ThingsBoard data-key types are treated as timeseries keys because dashboard exports
    often omit ``type`` for ordinary telemetry references.

    Args:
        item_type: Raw ``type`` value from one ThingsBoard data-key entry.

    Returns:
        One of the summary bucket names used by :func:`summarize_data_keys`.
    """
    if isinstance(item_type, str):
        return DATA_KEY_TYPE_BUCKET.get(item_type, "timeseries")
    return "timeseries"


def summarize_data_keys(configuration: dict[str, Any]) -> dict[str, list[str]]:
    """Collect timeseries, attribute, and function keys referenced in a dashboard.

    Args:
        configuration: Dashboard configuration payload to inspect.

    Returns:
        Sorted unique key names grouped into ``timeseries``, ``attributes``, and ``functions``.
    """
    collected = empty_data_key_summary()
    for item in iter_data_key_items(configuration):
        name = item.get("name")
        if not isinstance(name, str):
            continue
        collected[data_key_summary_bucket(item.get("type"))].append(name)
    return unique_data_key_summary(collected)


def summarize_widget_titles(configuration: dict[str, Any]) -> list[str]:
    """Collect the distinct widget titles present in a dashboard configuration."""
    return collect_string_field_values(configuration, "title")


def summarize_target_dashboards(configuration: dict[str, Any]) -> list[str]:
    """Collect linked target dashboard IDs referenced by navigation actions."""
    return collect_string_field_values(configuration, "targetDashboardId")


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
    for alias_id in iter_string_field_values(configuration, "entityAliasId"):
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
    return unique_strings(alias_names)


def collect_global_data_keys(dashboards: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Aggregate data-key summaries from summarized dashboards.

    Args:
        dashboards: Dashboard summaries produced by :func:`summarize_dashboard`.

    Returns:
        Sorted unique data-key names grouped by canonical summary bucket.
    """
    collected = empty_data_key_summary()
    for dashboard in dashboards:
        data_keys = dashboard.get("data_keys") or {}
        for bucket in DATA_KEY_SUMMARY_BUCKETS:
            collected[bucket].extend(data_keys.get(bucket) or [])
    return unique_data_key_summary(collected)


def collect_global_values(dashboards: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Aggregate alias and data-key values across all summarized dashboards."""
    return {
        "aliases": collect_global_alias_names(dashboards),
        **collect_global_data_keys(dashboards),
    }


def target_dashboard_link(target: str, dashboard_title_by_id: dict[str, str]) -> str:
    """Render one linked target dashboard reference for Markdown output.

    Args:
        target: Referenced ThingsBoard dashboard ID.
        dashboard_title_by_id: Dashboard titles keyed by dashboard ID from the same inventory.

    Returns:
        A Markdown inline-code dashboard ID, or title plus ID when the target exists in the
        current inventory.
    """
    title = dashboard_title_by_id.get(target)
    if title:
        return f"`{title}` (`{target}`)"
    return f"`{target}`"


def append_dashboard_markdown(
    lines: list[str],
    dashboard: dict[str, Any],
    dashboard_title_by_id: dict[str, str],
) -> None:
    """Append one dashboard's variable summary section to Markdown output.

    Args:
        lines: Mutable Markdown output lines.
        dashboard: Redacted dashboard summary from :func:`summarize_dashboard`.
        dashboard_title_by_id: Dashboard titles keyed by dashboard ID for rendering
            navigation targets.
    """
    lines.append(f"### `{dashboard['title']}`")
    lines.append("")
    dashboard_id_value = dashboard.get("id") or "unknown"
    lines.append(f"- Dashboard ID: `{dashboard_id_value}`")
    toolbar = dashboard.get("toolbar") or {}
    if toolbar:
        toolbar_summary = ", ".join(f"`{key}`=`{value}`" for key, value in toolbar.items())
        lines.append(f"- Toolbar/state: {toolbar_summary}")
    aliases = dashboard.get("aliases") or []
    if aliases:
        alias_names = backtick_list(
            [alias["alias"] for alias in aliases if alias.get("alias")]
        )
        lines.append(f"- Entity aliases ({len(aliases)}): {alias_names}")
    else:
        lines.append("- Entity aliases: none")
    append_backtick_list_line(
        lines,
        "Referenced aliases",
        dashboard.get("referenced_aliases") or [],
    )
    append_backtick_list_line(lines, "Filters", dashboard.get("filters") or [])
    data_keys = dashboard.get("data_keys") or {}
    append_backtick_list_line(lines, "Timeseries keys", data_keys.get("timeseries") or [])
    append_backtick_list_line(lines, "Attribute keys", data_keys.get("attributes") or [])
    append_backtick_list_line(lines, "Function keys", data_keys.get("functions") or [])
    append_backtick_list_line(lines, "Widget titles", dashboard.get("widget_titles") or [])
    target_dashboard_ids = dashboard.get("target_dashboard_ids") or []
    if target_dashboard_ids:
        rendered_targets = [
            target_dashboard_link(target, dashboard_title_by_id)
            for target in target_dashboard_ids
        ]
        lines.append(f"- Target dashboard IDs: {', '.join(rendered_targets)}")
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
    append_backtick_list_line(lines, "Entity aliases", global_values.get("aliases") or [])
    append_backtick_list_line(lines, "Timeseries keys", global_values.get("timeseries") or [])
    append_backtick_list_line(lines, "Attribute keys", global_values.get("attributes") or [])
    append_backtick_list_line(lines, "Function keys", global_values.get("functions") or [])
    lines.append("")
    lines.append("## Dashboard Inventory")
    lines.append("")
    for dashboard in inventory.get("dashboards", []):
        append_dashboard_markdown(lines, dashboard, dashboard_title_by_id)

    return "\n".join(lines).rstrip() + "\n"
