"""Existing-dashboard and layout helpers for the soil-by-block dashboard generator."""

from __future__ import annotations

import copy
from typing import Any

from scripts.thingsboard_dashboard_helpers import main_layout_from_dashboard
from scripts.thingsboard_soil_block_dashboard_generation import (
    WidgetEntry,
    merged_datasources,
    widget_id_for_block,
)
from scripts.thingsboard_soil_dashboard_helpers import member_blocks_for_widget_group

WIDGET_WIDTH = 24
WIDGET_HEIGHT = 5


def existing_widget_maps(
    existing_dashboard: dict[str, Any] | None,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, str]]:
    """Return widget, layout, and title-to-id lookups from an existing dashboard."""
    widgets: dict[str, Any] = {}
    layout_widgets: dict[str, Any] = {}
    titles_to_ids: dict[str, str] = {}

    if isinstance(existing_dashboard, dict):
        configuration = existing_dashboard.get("configuration")
        if isinstance(configuration, dict):
            raw_widgets = configuration.get("widgets")
            if isinstance(raw_widgets, dict):
                widgets = raw_widgets
                for widget_id, widget in widgets.items():
                    if not isinstance(widget_id, str) or not isinstance(widget, dict):
                        continue
                    config = widget.get("config")
                    if not isinstance(config, dict):
                        continue
                    title = config.get("title")
                    if isinstance(title, str) and title:
                        titles_to_ids[title] = widget_id

    main_layout = main_layout_from_dashboard(existing_dashboard)
    if isinstance(main_layout, dict):
        raw_layout_widgets = main_layout.get("widgets")
        if isinstance(raw_layout_widgets, dict):
            layout_widgets = raw_layout_widgets

    return widgets, layout_widgets, titles_to_ids


def existing_widget_id_for_group(
    group_name: str,
    *,
    existing_widget_ids: set[str],
    title_to_widget_id: dict[str, str],
) -> str | None:
    """Pick the existing widget ID that should anchor one rendered group."""
    exact_id = title_to_widget_id.get(group_name)
    if isinstance(exact_id, str):
        return exact_id
    generated_id = widget_id_for_block(group_name)
    if generated_id in existing_widget_ids:
        return generated_id
    for block in member_blocks_for_widget_group(group_name):
        member_id = title_to_widget_id.get(block)
        if isinstance(member_id, str):
            return member_id
        generated_member_id = widget_id_for_block(block)
        if generated_member_id in existing_widget_ids:
            return generated_member_id
    return None


def preferred_widget_size(existing_dashboard: dict[str, Any] | None) -> tuple[int, int]:
    """Return the preferred widget size from an existing dashboard when available."""
    main_layout = main_layout_from_dashboard(existing_dashboard)
    if isinstance(main_layout, dict):
        layout_widgets = main_layout.get("widgets")
        if isinstance(layout_widgets, dict):
            for cell in layout_widgets.values():
                if not isinstance(cell, dict):
                    continue
                size_x = cell.get("sizeX")
                size_y = cell.get("sizeY")
                if isinstance(size_x, int) and isinstance(size_y, int):
                    return size_x, size_y
    if isinstance(existing_dashboard, dict):
        configuration = existing_dashboard.get("configuration")
        if isinstance(configuration, dict):
            widgets = configuration.get("widgets")
            if isinstance(widgets, dict):
                for widget in widgets.values():
                    if not isinstance(widget, dict):
                        continue
                    size_x = widget.get("sizeX")
                    size_y = widget.get("sizeY")
                    if isinstance(size_x, int) and isinstance(size_y, int):
                        return size_x, size_y
    return WIDGET_WIDTH, WIDGET_HEIGHT


def configured_widget(
    group_name: str,
    entries: list[WidgetEntry],
    *,
    widget_id: str,
    existing_widget: dict[str, Any] | None,
    default_size: tuple[int, int],
) -> dict[str, Any]:
    """Clone a template widget and combine all sensors for one rendered group."""
    widget = copy.deepcopy(entries[0].widget)
    size_x, size_y = default_size
    if isinstance(existing_widget, dict):
        existing_size_x = existing_widget.get("sizeX")
        existing_size_y = existing_widget.get("sizeY")
        if isinstance(existing_size_x, int) and isinstance(existing_size_y, int):
            size_x, size_y = existing_size_x, existing_size_y
    widget["sizeX"] = size_x
    widget["sizeY"] = size_y
    widget["id"] = widget_id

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
