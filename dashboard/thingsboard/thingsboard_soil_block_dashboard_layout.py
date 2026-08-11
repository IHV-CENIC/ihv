"""Compose generated soil-by-block widgets with stable ThingsBoard layout cells.

Existing-dashboard reconciliation and widget construction belong to their direct sibling
owners. This module sequences those results and assigns preserved or newly stacked positions.
"""

from __future__ import annotations

import copy as _copy
from dataclasses import dataclass as _dataclass
from typing import Any as _Any

from dashboard.thingsboard.thingsboard_soil_block_dashboard_existing import (
    existing_dashboard_maps as _existing_dashboard_maps,
)
from dashboard.thingsboard.thingsboard_soil_block_dashboard_existing import (
    existing_widget_id_for_group as _existing_widget_id_for_group,
)
from dashboard.thingsboard.thingsboard_soil_block_dashboard_existing import (
    preferred_widget_size as _preferred_widget_size,
)
from dashboard.thingsboard.thingsboard_soil_block_dashboard_widgets import (
    configured_widget as _configured_widget,
)
from dashboard.thingsboard.thingsboard_soil_block_dashboard_widgets import (
    widget_id_for_block as _widget_id_for_block,
)
from dashboard.thingsboard.thingsboard_soil_block_entry_contract import (
    WidgetEntry as _WidgetEntry,
)
from dashboard.thingsboard.thingsboard_soil_block_entry_discovery import (
    ordered_widget_groups as _ordered_widget_groups,
)
from dashboard.thingsboard.thingsboard_soil_dashboard_helpers import (
    widget_group_for_block as _widget_group_for_block,
)


@_dataclass(frozen=True)
class GeneratedWidgetMaps:
    """Hold generated widget payloads and their matching layout cells.

    Attributes:
        widgets: Generated dashboard widgets keyed by deterministic widget ID.
        layout_widgets: Matching main-layout cells keyed by widget ID.
    """

    widgets: dict[str, _Any]
    layout_widgets: dict[str, _Any]


def generated_widget_maps(
    mapping: dict[str, _Any],
    entries: list[_WidgetEntry],
    existing_dashboard: dict[str, _Any] | None,
) -> GeneratedWidgetMaps:
    """Compose soil-block widgets and layout cells with stable live placement.

    Args:
        mapping: Device/block mapping used to order rendered block groups.
        entries: Supported standard and quad soil-widget entries.
        existing_dashboard: Optional export used to retain dimensions, IDs, and positions.

    Returns:
        Generated widget and main-layout maps keyed by deterministic widget ID.
    """

    default_size = _preferred_widget_size(existing_dashboard)
    existing = _existing_dashboard_maps(existing_dashboard)
    existing_ids = set(existing.widgets) | set(existing.layout_cells)
    next_row = _next_generated_row(existing.layout_cells, default_size[1])
    widgets: dict[str, _Any] = {}
    layout_widgets: dict[str, _Any] = {}

    for group_name in _ordered_widget_groups(mapping, entries):
        group_entries = [
            entry for entry in entries if _widget_group_for_block(entry.block) == group_name
        ]
        existing_id = _existing_widget_id_for_group(
            group_name,
            existing_widget_ids=existing_ids,
            title_to_widget_id=existing.title_to_widget_id,
        )
        existing_widget, existing_cell = _existing_group_payloads(
            existing_id,
            existing.widgets,
            existing.layout_cells,
        )
        widget_id = _widget_id_for_block(group_name)
        widget = _configured_widget(
            group_name,
            group_entries,
            widget_id=widget_id,
            existing_widget=existing_widget,
            default_size=default_size,
        )
        widgets[widget_id] = widget
        row, col = _layout_position(existing_cell, next_row)
        layout_widgets[widget_id] = _layout_payload(
            row=row,
            col=col,
            size_x=widget["sizeX"],
            size_y=widget["sizeY"],
            existing_cell=existing_cell,
        )
        if existing_cell is None:
            next_row += widget["sizeY"]

    return GeneratedWidgetMaps(widgets=widgets, layout_widgets=layout_widgets)


def _next_generated_row(existing_cells: dict[str, _Any], default_height: int) -> int:
    """Return the first unused row below object-shaped existing layout cells.

    Args:
        existing_cells: Existing main-layout cells keyed by widget ID.
        default_height: Height used when an existing cell omits ``sizeY``.

    Returns:
        The first row below every existing layout cell, or zero for an empty layout.
    """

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
    existing_widgets: dict[str, _Any],
    existing_cells: dict[str, _Any],
) -> tuple[dict[str, _Any] | None, dict[str, _Any] | None]:
    """Return object-shaped existing widget and layout payloads for a group.

    Args:
        widget_id: Existing widget identifier selected for the rendered group.
        existing_widgets: Existing widget payloads keyed by ID.
        existing_cells: Existing layout cells keyed by ID.

    Returns:
        The matching widget and layout cell, substituting ``None`` for malformed values.
    """

    if widget_id is None:
        return None, None
    widget = existing_widgets.get(widget_id)
    cell = existing_cells.get(widget_id)
    return (
        widget if isinstance(widget, dict) else None,
        cell if isinstance(cell, dict) else None,
    )


def _layout_position(
    existing_cell: dict[str, _Any] | None,
    next_row: int,
) -> tuple[int, int]:
    """Return a preserved integer position or the next default stacked row.

    Args:
        existing_cell: Existing layout cell for the rendered group.
        next_row: Row reserved for the next newly generated cell.

    Returns:
        A ``(row, column)`` pair with malformed existing coordinates replaced by defaults.
    """

    if existing_cell is None:
        return next_row, 0
    row = existing_cell.get("row")
    col = existing_cell.get("col")
    return row if isinstance(row, int) else next_row, col if isinstance(col, int) else 0


def _layout_payload(
    *,
    row: int,
    col: int,
    size_x: int,
    size_y: int,
    existing_cell: dict[str, _Any] | None = None,
) -> dict[str, _Any]:
    """Build or preserve one ThingsBoard widget layout cell.

    Args:
        row: Grid row for a newly generated cell.
        col: Grid column for a newly generated cell.
        size_x: Widget width for a newly generated cell.
        size_y: Widget height for a newly generated cell.
        existing_cell: Existing cell to clone instead of rebuilding.

    Returns:
        A detached existing cell or a new layout payload.
    """

    if isinstance(existing_cell, dict):
        return _copy.deepcopy(existing_cell)
    return {
        "sizeX": size_x,
        "sizeY": size_y,
        "mobileHeight": None,
        "row": row,
        "col": col,
    }


__all__ = ["GeneratedWidgetMaps", "generated_widget_maps"]
