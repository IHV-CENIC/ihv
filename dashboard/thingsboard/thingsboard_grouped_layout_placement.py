"""Place grouped ThingsBoard dashboard widgets on exact or default grid cells."""

from __future__ import annotations

from typing import Any

from dashboard.thingsboard.thingsboard_grouped_layout_helpers import (
    group_key_title as _group_key_title,
    ordered_group_names as _ordered_group_names,
)
from dashboard.thingsboard.thingsboard_grouped_layout_order import SLOPE_ORDER as _SLOPE_ORDER
from dashboard.thingsboard.thingsboard_grouped_layout_source import (
    layout_cell_column as _layout_cell_column,
    layout_cell_position as _layout_cell_position,
    sorted_layout_cells as _sorted_layout_cells,
)


def exact_layout_positions(
    ordered_keys: list[Any],
    source_cells: dict[str, dict[str, Any]],
    *,
    group_by_slope: bool,
) -> dict[Any, tuple[int, int]]:
    """Return exact row/column positions for keys present in the layout source.

    Args:
        ordered_keys: Group keys that will be rendered in the generated dashboard.
        source_cells: Existing layout cells keyed by widget title.
        group_by_slope: Whether group keys are ``(block, slope)`` tuples.

    Returns:
        Exact ``(row, col)`` positions keyed by render group. Keys without a matching
        title or integer cell coordinates are omitted.
    """
    positions: dict[Any, tuple[int, int]] = {}
    for group_key in ordered_keys:
        title = _group_key_title(group_key, group_by_slope=group_by_slope)
        cell = source_cells.get(title)
        if not isinstance(cell, dict):
            continue
        position = _layout_cell_position(cell)
        if position is not None:
            positions[group_key] = position
    return positions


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
        default_columns = [0, widget_size[0]]

    used_groups = {
        group_name for groups in column_group_order.values() for group_name in groups
    }
    remaining_groups = [
        group_name for group_name in default_groups if group_name not in used_groups
    ]
    for index, group_name in enumerate(remaining_groups):
        col = default_columns[index % len(default_columns)]
        column_group_order.setdefault(col, [])
        column_group_order[col].append(group_name)

    positions: dict[Any, tuple[int, int]] = {}
    for col in sorted(column_group_order):
        next_row = _next_row_for_column(occupied_positions, col, widget_size[1])
        for group_name in column_group_order[col]:
            if group_by_slope:
                for slope in _SLOPE_ORDER:
                    next_row = _add_default_position(
                        (group_name, slope),
                        grouped=grouped,
                        occupied_positions=occupied_positions,
                        positions=positions,
                        next_row=next_row,
                        col=col,
                        widget_height=widget_size[1],
                    )
            else:
                next_row = _add_default_position(
                    group_name,
                    grouped=grouped,
                    occupied_positions=occupied_positions,
                    positions=positions,
                    next_row=next_row,
                    col=col,
                    widget_height=widget_size[1],
                )

    return {
        group_key: positions[group_key]
        for group_key in ordered_keys
        if group_key not in occupied_positions and group_key in positions
    }


def _next_row_for_column(
    occupied_positions: dict[Any, tuple[int, int]],
    col: int,
    widget_height: int,
) -> int:
    """Return the first default row below existing widgets in one column.

    Args:
        occupied_positions: Already assigned group positions.
        col: Column receiving default-positioned widgets.
        widget_height: Height to reserve between stacked widgets.

    Returns:
        The next available row in ``col``.
    """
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
    """Place one group at the next default row when it still needs a position.

    Args:
        group_key: Group key to position.
        grouped: Present groups from the generated dashboard payload.
        occupied_positions: Groups already placed by exact source layout matches.
        positions: Mutable default-position map to update.
        next_row: Candidate row for the new placement.
        col: Column receiving the group.
        widget_height: Height to reserve after a placed widget.

    Returns:
        The next row to use after this group is considered.
    """
    if group_key not in grouped or group_key in occupied_positions:
        return next_row
    positions[group_key] = (next_row, col)
    return next_row + widget_height


__all__ = ["default_layout_positions", "exact_layout_positions"]
