"""Markdown rendering for ThingsBoard variable inventory summaries."""

from __future__ import annotations

from typing import Any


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
        dashboard: Redacted dashboard summary from the variable summary collector.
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
    """Render the collected ThingsBoard variables inventory as Markdown.

    Args:
        inventory: Redacted inventory payload returned by the ThingsBoard variables probe.

    Returns:
        Markdown review document ending in a trailing newline.
    """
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
