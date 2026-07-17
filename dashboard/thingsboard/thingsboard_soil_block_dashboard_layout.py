"""Existing-dashboard and layout helpers for the soil-by-block dashboard generator."""

from __future__ import annotations

import copy
from typing import Any

from dashboard.thingsboard.thingsboard_dashboard_helpers import (
    dashboard_widgets,
    main_layout_widgets,
    preferred_widget_size_or_default,
    widget_size_from_payload,
    widget_titles_by_id,
)
from dashboard.thingsboard.thingsboard_datasource_helpers import clone_widget_shell
from dashboard.thingsboard.thingsboard_soil_block_dashboard_generation import (
    merged_datasources,
    widget_id_for_block,
)
from dashboard.thingsboard.thingsboard_soil_block_entry_discovery import WidgetEntry
from dashboard.thingsboard.thingsboard_soil_dashboard_helpers import (
    member_blocks_for_widget_group,
)

WIDGET_WIDTH = 24
WIDGET_HEIGHT = 5


def existing_widget_maps(
    existing_dashboard: dict[str, Any] | None,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, str]]:
    """Return widget, layout, and title-to-id lookups from an existing dashboard.

    Args:
        existing_dashboard: Dashboard export used to preserve widget IDs and layout cells.

    Returns:
        A tuple containing the dashboard widget map, main-layout widget map, and widget
        IDs keyed by widget title. Missing or malformed sections are returned as empty
        maps.
    """
    widgets = dashboard_widgets(existing_dashboard)
    layout_widgets = main_layout_widgets(existing_dashboard)
    titles_to_ids = {
        title: widget_id
        for widget_id, title in widget_titles_by_id(existing_dashboard).items()
    }
    return widgets, layout_widgets, titles_to_ids


def _existing_widget_id_for_name(
    name: str,
    *,
    existing_widget_ids: set[str],
    title_to_widget_id: dict[str, str],
) -> str | None:
    """Return an existing widget ID that matches one rendered widget name.

    Args:
        name: Widget title or block/group name to resolve.
        existing_widget_ids: Existing widget IDs from dashboard and layout maps.
        title_to_widget_id: Existing widget IDs keyed by widget title.

    Returns:
        The existing widget ID matched by title or deterministic generated ID, or
        ``None`` when the dashboard has no matching widget.
    """
    exact_id = title_to_widget_id.get(name)
    if isinstance(exact_id, str):
        return exact_id
    generated_id = widget_id_for_block(name)
    if generated_id in existing_widget_ids:
        return generated_id
    return None


def existing_widget_id_for_group(
    group_name: str,
    *,
    existing_widget_ids: set[str],
    title_to_widget_id: dict[str, str],
) -> str | None:
    """Pick the existing widget ID that should anchor one rendered group.

    Grouped dashboards preserve layout by first matching the rendered group name, then
    matching any concrete block names represented by that group.

    Args:
        group_name: Rendered block-group title for the generated widget.
        existing_widget_ids: Existing widget IDs from dashboard and layout maps.
        title_to_widget_id: Existing widget IDs keyed by widget title.

    Returns:
        The existing widget ID that should provide the widget/layout anchor, or
        ``None`` when no dashboard widget matches the group or its member blocks.
    """
    existing_id = _existing_widget_id_for_name(
        group_name,
        existing_widget_ids=existing_widget_ids,
        title_to_widget_id=title_to_widget_id,
    )
    if existing_id is not None:
        return existing_id
    for block in member_blocks_for_widget_group(group_name):
        if block == group_name:
            continue
        existing_id = _existing_widget_id_for_name(
            block,
            existing_widget_ids=existing_widget_ids,
            title_to_widget_id=title_to_widget_id,
        )
        if existing_id is not None:
            return existing_id
    return None


def preferred_widget_size(existing_dashboard: dict[str, Any] | None) -> tuple[int, int]:
    """Return the preferred widget size from an existing dashboard when available.

    Args:
        existing_dashboard: Existing dashboard export used to preserve layout sizing.

    Returns:
        The first dashboard-specific widget size, or this soil-by-block module's default
        ``(WIDGET_WIDTH, WIDGET_HEIGHT)`` size.
    """
    return preferred_widget_size_or_default(existing_dashboard, (WIDGET_WIDTH, WIDGET_HEIGHT))


def configured_widget(
    group_name: str,
    entries: list[WidgetEntry],
    *,
    widget_id: str,
    existing_widget: dict[str, Any] | None,
    default_size: tuple[int, int],
) -> dict[str, Any]:
    """Clone a template widget and combine all sensors for one rendered group.

    Args:
        group_name: Rendered block-group title for the generated widget.
        entries: Template widget entries that should be merged into the group.
        widget_id: Deterministic ID to assign to the generated widget.
        existing_widget: Existing dashboard widget used to preserve custom dimensions.
        default_size: Generator-specific ``(width, height)`` fallback.

    Returns:
        A generated ThingsBoard widget payload for ``group_name``.

    Raises:
        ValueError: If the template widget has no object-shaped ``config`` payload.
    """
    size_x, size_y = widget_size_from_payload(existing_widget) or default_size
    widget = clone_widget_shell(
        entries[0].widget,
        widget_id=widget_id,
        widget_size=(size_x, size_y),
    )

    config = widget.get("config")
    if not isinstance(config, dict):
        raise ValueError(f"Widget {entries[0].widget_id} is missing config")
    config["title"] = group_name if group_name != "UNASSIGNED" else "Unassigned"
    config["datasources"] = merged_datasources(entries)
    return widget


def layout_payload(
    *,
    row: int,
    col: int,
    size_x: int,
    size_y: int,
    existing_cell: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a ThingsBoard layout cell for a widget."""
    if isinstance(existing_cell, dict):
        return copy.deepcopy(existing_cell)
    return {
        "sizeX": size_x,
        "sizeY": size_y,
        "mobileHeight": None,
        "row": row,
        "col": col,
    }
