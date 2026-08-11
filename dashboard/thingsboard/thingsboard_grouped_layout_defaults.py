"""Assign fallback grid positions for grouped ThingsBoard dashboard widgets."""

from __future__ import annotations

from typing import Any

from dashboard.thingsboard.thingsboard_grouped_layout_helpers import (
    ordered_group_names as _ordered_group_names,
)
from dashboard.thingsboard.thingsboard_grouped_layout_order import SLOPE_ORDER as _SLOPE_ORDER
from dashboard.thingsboard.thingsboard_grouped_layout_source import (
    layout_cell_column as _layout_cell_column,
    sorted_layout_cells as _sorted_layout_cells,
)


def default_layout_positions(
    mapping: dict[str, Any],
    grouped: dict[Any, list[Any]],
    source_cells: dict[str, dict[str, Any]],
    ordered_keys: list[Any],
    *,
    group_by_slope: bool,
    widget_size: tuple[int, int],
    occupied_positions: dict[Any, tuple[int, int]],
) -> dict[Any, tuple[int, int]]:
    """Assign default row/column positions when exact titles are unavailable.

    Args:
        mapping: Block mapping with the canonical ``by_block`` order.
        grouped: Present groups from the generated dashboard payload.
        source_cells: Existing layout cells keyed by widget title.
        ordered_keys: Render order for the generated dashboard groups.
        group_by_slope: Whether group keys are ``(block, slope)`` tuples.
        widget_size: ``(width, height)`` pair used to space default positions.
        occupied_positions: Groups already placed by exact source layout matches.

    Returns:
        Default ``(row, col)`` positions for groups not already present in
        ``occupied_positions``, ordered to match ``ordered_keys``.
    """

    column_group_order = _default_column_group_order(
        mapping,
        grouped,
        source_cells,
        widget_width=widget_size[0],
    )
    positions = _positions_by_column(
        column_group_order,
        grouped=grouped,
        group_by_slope=group_by_slope,
        occupied_positions=occupied_positions,
        widget_height=widget_size[1],
    )
    return {
        group_key: positions[group_key]
        for group_key in ordered_keys
        if group_key not in occupied_positions and group_key in positions
    }


def _default_column_group_order(
    mapping: dict[str, Any],
    grouped: dict[Any, list[Any]],
    source_cells: dict[str, dict[str, Any]],
    *,
    widget_width: int,
) -> dict[int, list[str]]:
    """Assign canonical group names to reused or synthetic grid columns."""

    default_groups = _ordered_group_names(mapping, grouped)
    default_columns: list[int] = []
    column_group_order: dict[int, list[str]] = {}

    for title, cell in _sorted_layout_cells(source_cells):
        col = _layout_cell_column(cell)
        if col is not None and col not in default_columns:
            default_columns.append(col)
        block = title.split(" / ")[0]
        if block not in default_groups or col is None:
            continue
        column_group_order.setdefault(col, [])
        if block not in column_group_order[col]:
            column_group_order[col].append(block)

    default_columns.sort()
    if not default_columns:
        default_columns = [0, widget_width]
    used_groups = {
        group_name for groups in column_group_order.values() for group_name in groups
    }
    remaining_groups = [
        group_name for group_name in default_groups if group_name not in used_groups
    ]
    for index, group_name in enumerate(remaining_groups):
        col = default_columns[index % len(default_columns)]
        column_group_order.setdefault(col, []).append(group_name)
    return column_group_order


def _positions_by_column(
    column_group_order: dict[int, list[str]],
    *,
    grouped: dict[Any, list[Any]],
    group_by_slope: bool,
    occupied_positions: dict[Any, tuple[int, int]],
    widget_height: int,
) -> dict[Any, tuple[int, int]]:
    """Stack present groups below exact placements in each assigned column."""

    positions: dict[Any, tuple[int, int]] = {}
    for col in sorted(column_group_order):
        next_row = _next_row_for_column(occupied_positions, col, widget_height)
        for group_name in column_group_order[col]:
            group_keys = (
                [(group_name, slope) for slope in _SLOPE_ORDER]
                if group_by_slope
                else [group_name]
            )
            for group_key in group_keys:
                next_row = _add_default_position(
                    group_key,
                    grouped=grouped,
                    occupied_positions=occupied_positions,
                    positions=positions,
                    next_row=next_row,
                    col=col,
                    widget_height=widget_height,
                )
    return positions


def _next_row_for_column(
    occupied_positions: dict[Any, tuple[int, int]],
    col: int,
    widget_height: int,
) -> int:
    """Return the first default row below existing widgets in one column."""

    existing_rows = [
        row for row, position_col in occupied_positions.values() if position_col == col
    ]
    return max(existing_rows) + widget_height if existing_rows else 0


def _add_default_position(
    group_key: Any,
    *,
    grouped: dict[Any, list[Any]],
    occupied_positions: dict[Any, tuple[int, int]],
    positions: dict[Any, tuple[int, int]],
    next_row: int,
    col: int,
    widget_height: int,
) -> int:
    """Place one present, unoccupied group at the next default row."""

    if group_key not in grouped or group_key in occupied_positions:
        return next_row
    positions[group_key] = (next_row, col)
    return next_row + widget_height


__all__ = ["default_layout_positions"]
