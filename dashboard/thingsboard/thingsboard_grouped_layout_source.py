"""Read reusable ThingsBoard layout source data for grouped dashboards.

Grouped dashboard generators use this module to recover widget titles, grid
coordinates, and dimensions from an optional existing dashboard export. Layout
ordering and placement policy live in dedicated sibling modules.
"""

from __future__ import annotations

from typing import Any

from dashboard.thingsboard.thingsboard_dashboard_helpers import (
    main_layout_widgets,
    preferred_widget_size_or_default,
    widget_titles_by_id,
)


GROUPED_WIDGET_SIZE = (14, 10)


def title_to_layout_cells(
    layout_dashboard: dict[str, Any] | None,
) -> dict[str, dict[str, Any]]:
    """Build a title-to-layout-cell lookup from an existing dashboard export.

    Args:
        layout_dashboard: Dashboard export used as the layout source.

    Returns:
        Layout cells keyed by widget title. Widgets without a title or matching layout cell
        are omitted.
    """
    layout_widgets = main_layout_widgets(layout_dashboard)
    titles_by_id = widget_titles_by_id(layout_dashboard)
    result: dict[str, dict[str, Any]] = {}
    for widget_id, title in titles_by_id.items():
        cell = layout_widgets.get(widget_id)
        if isinstance(cell, dict):
            result[title] = cell
    return result


def preferred_widget_size(layout_dashboard: dict[str, Any] | None) -> tuple[int, int]:
    """Return the preferred grouped-widget size from the layout source.

    Args:
        layout_dashboard: Existing dashboard export used as the layout source.

    Returns:
        The first dashboard-specific widget size, or this generator family's default
        ``GROUPED_WIDGET_SIZE`` when no size is present.
    """
    return preferred_widget_size_or_default(layout_dashboard, GROUPED_WIDGET_SIZE)


def layout_cell_column(cell: dict[str, Any]) -> int | None:
    """Return a layout cell column when it is an integer.

    Args:
        cell: ThingsBoard layout cell payload.

    Returns:
        The integer ``col`` value, or ``None`` when it is missing or malformed.
    """
    col = cell.get("col")
    if isinstance(col, int):
        return col
    return None


def layout_cell_position(cell: dict[str, Any]) -> tuple[int, int] | None:
    """Return a layout cell ``(row, col)`` position when both fields are integers.

    Args:
        cell: ThingsBoard layout cell payload.

    Returns:
        The integer row and column pair, or ``None`` when either coordinate is
        missing or malformed.
    """
    row = cell.get("row")
    col = layout_cell_column(cell)
    if isinstance(row, int) and col is not None:
        return row, col
    return None


def sorted_layout_cells(
    source_cells: dict[str, dict[str, Any]],
) -> list[tuple[str, dict[str, Any]]]:
    """Return layout cells in ThingsBoard display order.

    Args:
        source_cells: Existing layout cells keyed by widget title.

    Returns:
        ``source_cells`` entries sorted by ThingsBoard column, then row. Missing or
        malformed coordinates sort as zero.
    """
    return sorted(source_cells.items(), key=lambda item: _layout_cell_sort_key(item[1]))


def _layout_cell_sort_key(cell: dict[str, Any]) -> tuple[int, int]:
    """Return a stable display-order sort key for one layout cell.

    Args:
        cell: ThingsBoard layout cell payload.

    Returns:
        A ``(col, row)`` tuple. Missing or malformed coordinates sort as zero.
    """
    position = layout_cell_position(cell)
    if position is None:
        return layout_cell_column(cell) or 0, 0
    row, col = position
    return col, row


__all__ = [
    "GROUPED_WIDGET_SIZE",
    "layout_cell_column",
    "layout_cell_position",
    "preferred_widget_size",
    "sorted_layout_cells",
    "title_to_layout_cells",
]
