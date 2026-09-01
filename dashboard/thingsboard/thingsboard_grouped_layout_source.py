"""Interpret reusable ThingsBoard layout cells for grouped dashboards.

The shared dashboard reader recovers existing widgets, titles, cells, and dimensions. This
module retains only grouped-dashboard coordinate interpretation; layout ordering and placement
policy live in dedicated sibling modules.
"""

from __future__ import annotations

from typing import Any

GROUPED_WIDGET_SIZE = (14, 10)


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
    "sorted_layout_cells",
]
