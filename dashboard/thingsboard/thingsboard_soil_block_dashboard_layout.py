"""Existing-dashboard and layout helpers for the soil-by-block dashboard generator."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any

from dashboard.thingsboard.thingsboard_dashboard_helpers import (
    dashboard_widgets,
    main_layout_from_dashboard,
    main_layout_widgets,
    preferred_widget_size_or_default,
    widget_size_from_payload,
    widget_titles_by_id,
)
from dashboard.thingsboard.thingsboard_dashboard_templates import required_mapping
from dashboard.thingsboard.thingsboard_datasource_helpers import clone_widget_shell
from dashboard.thingsboard.thingsboard_soil_block_dashboard_generation import (
    merged_datasources,
    widget_id_for_block,
)
from dashboard.thingsboard.thingsboard_soil_block_entry_contract import WidgetEntry
from dashboard.thingsboard.thingsboard_soil_block_entry_discovery import (
    ordered_widget_groups,
)
from dashboard.thingsboard.thingsboard_soil_dashboard_helpers import (
    member_blocks_for_widget_group,
    widget_group_for_block,
)

WIDGET_WIDTH = 24
WIDGET_HEIGHT = 5


@dataclass(frozen=True)
class GeneratedWidgetMaps:
    """Hold generated widget payloads and their matching layout cells.

    Attributes:
        widgets: Generated dashboard widgets keyed by deterministic widget ID.
        layout_widgets: Matching main-layout cells keyed by widget ID.
    """

    widgets: dict[str, Any]
    layout_widgets: dict[str, Any]


def preserve_existing_layout_settings(
    main_layout: dict[str, Any],
    existing_dashboard: dict[str, Any] | None,
) -> None:
    """Copy non-widget main-layout settings from an existing dashboard.

    Args:
        main_layout: Generated dashboard main layout to update in place.
        existing_dashboard: Optional dashboard export whose grid settings should
            be preserved.
    """
    existing_main_layout = main_layout_from_dashboard(existing_dashboard)
    if not isinstance(existing_main_layout, dict):
        return
    for key, value in existing_main_layout.items():
        if key != "widgets":
            main_layout[key] = copy.deepcopy(value)


def generated_widget_maps(
    mapping: dict[str, Any],
    entries: list[WidgetEntry],
    existing_dashboard: dict[str, Any] | None,
) -> GeneratedWidgetMaps:
    """Compose soil-block widgets and layout cells with stable live placement.

    Args:
        mapping: Device/block mapping used to order rendered block groups.
        entries: Supported standard and quad soil-widget entries.
        existing_dashboard: Optional dashboard export used to retain widget
            dimensions, IDs, and layout positions.

    Returns:
        Generated widget and main-layout maps keyed by deterministic widget ID.
    """
    default_size = preferred_widget_size(existing_dashboard)
    existing_widgets, existing_cells, title_to_widget_id = existing_widget_maps(
        existing_dashboard
    )
    existing_ids = set(existing_widgets) | set(existing_cells)
    next_row = _next_generated_row(existing_cells, default_size[1])
    widgets: dict[str, Any] = {}
    layout_widgets: dict[str, Any] = {}

    for group_name in ordered_widget_groups(mapping, entries):
        group_entries = [
            entry for entry in entries if widget_group_for_block(entry.block) == group_name
        ]
        existing_id = existing_widget_id_for_group(
            group_name,
            existing_widget_ids=existing_ids,
            title_to_widget_id=title_to_widget_id,
        )
        existing_widget, existing_cell = _existing_group_payloads(
            existing_id,
            existing_widgets,
            existing_cells,
        )
        widget_id = widget_id_for_block(group_name)
        widget = configured_widget(
            group_name,
            group_entries,
            widget_id=widget_id,
            existing_widget=existing_widget,
            default_size=default_size,
        )
        widgets[widget_id] = widget
        row, col = _layout_position(existing_cell, next_row)
        layout_widgets[widget_id] = layout_payload(
            row=row,
            col=col,
            size_x=widget["sizeX"],
            size_y=widget["sizeY"],
            existing_cell=existing_cell,
        )
        if existing_cell is None:
            next_row += widget["sizeY"]

    return GeneratedWidgetMaps(widgets=widgets, layout_widgets=layout_widgets)


def _next_generated_row(existing_cells: dict[str, Any], default_height: int) -> int:
    """Return the first unused row below all object-shaped existing cells."""
    return max(
        (
            cell.get("row", 0) + cell.get("sizeY", default_height)
            for cell in existing_cells.values()
            if isinstance(cell, dict)
        ),
        default=0,
    )


def _existing_group_payloads(
    widget_id: str | None,
    existing_widgets: dict[str, Any],
    existing_cells: dict[str, Any],
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Return object-shaped existing widget and layout payloads for a group."""
    if widget_id is None:
        return None, None
    widget = existing_widgets.get(widget_id)
    cell = existing_cells.get(widget_id)
    return (
        widget if isinstance(widget, dict) else None,
        cell if isinstance(cell, dict) else None,
    )


def _layout_position(existing_cell: dict[str, Any] | None, next_row: int) -> tuple[int, int]:
    """Return an existing integer position or the next default stacked row."""
    if existing_cell is None:
        return next_row, 0
    row = existing_cell.get("row")
    col = existing_cell.get("col")
    return row if isinstance(row, int) else next_row, col if isinstance(col, int) else 0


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

    config = required_mapping(
        widget,
        "config",
        f"Widget {entries[0].widget_id} is missing config",
    )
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
