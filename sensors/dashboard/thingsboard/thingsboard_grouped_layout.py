"""Place grouped ThingsBoard dashboard widgets from an existing layout.

Grouped dashboards render one widget per block group, or per block group and slope. A new
render keeps each widget at the cell of the same title in the existing dashboard. Groups
without such a cell go below the placed widgets of a reused or synthetic column, in canonical
block and slope order. :func:`grouped_layout_positions` owns that sequence. The shared
dashboard reader recovers the existing titles, cells, and widget size.
"""

from __future__ import annotations

from typing import Any

from sensors.thingsboard.thingsboard_block_groups import widget_group_for_block

GROUPED_WIDGET_SIZE = (14, 10)
_SLOPE_ORDER = ("upslope", "downslope")


def widget_title(
    block: str,
    slope: str | None = None,
    *,
    group_by_slope: bool,
) -> str:
    """Build the widget title shown in the grouped dashboard."""
    if group_by_slope and slope is not None:
        return f"{block} / {slope}"
    return block


def _group_key_title(group_key: Any, *, group_by_slope: bool) -> str:
    """Return the display title for a grouped widget key."""
    if group_by_slope:
        block, slope = group_key
        return widget_title(block, slope, group_by_slope=group_by_slope)
    return widget_title(group_key, group_by_slope=group_by_slope)


def grouped_layout_positions(
    mapping: dict[str, Any],
    grouped: dict[Any, list[Any]],
    source_cells: dict[str, dict[str, Any]],
    *,
    group_by_slope: bool,
    widget_size: tuple[int, int],
) -> tuple[list[Any], dict[Any, tuple[int, int]]]:
    """Return the render order and grid position of each present widget group.

    Groups whose title has an existing cell with integer coordinates keep that cell. The
    other groups get default positions below the placed widgets of their column.

    Args:
        mapping: Block mapping with the canonical ``by_block`` order.
        grouped: Present groups from the generated dashboard payload.
        source_cells: Existing layout cells keyed by rendered widget title.
        group_by_slope: Whether group keys are ``(block, slope)`` tuples.
        widget_size: ``(width, height)`` pair used to space default positions.

    Returns:
        The present group keys in render order, and their ``(row, col)`` positions.
    """
    ordered_keys = _ordered_group_keys(
        mapping,
        grouped,
        source_cells,
        group_by_slope=group_by_slope,
    )
    positions = _exact_layout_positions(
        ordered_keys,
        source_cells,
        group_by_slope=group_by_slope,
    )
    if len(positions) < len(ordered_keys):
        positions.update(
            _default_layout_positions(
                mapping,
                grouped,
                source_cells,
                ordered_keys,
                group_by_slope=group_by_slope,
                widget_size=widget_size,
                occupied_positions=positions,
            )
        )
    return ordered_keys, positions


def _ordered_group_names(
    mapping: dict[str, Any],
    grouped: dict[Any, list[Any]],
) -> list[str]:
    """Return present widget group names in canonical block-map order.

    Extracts the group name from each key in *grouped* (the first item of a
    ``(block, slope)`` key) and orders them according to the ``by_block``
    canonical ordering, with any remaining groups appended in sorted order.
    """
    present = {
        group_key[0] if isinstance(group_key, tuple) else group_key for group_key in grouped
    }
    by_block = mapping.get("by_block")
    block_order: list[str] = []
    if isinstance(by_block, dict):
        for block in by_block:
            group_name = widget_group_for_block(block)
            if group_name in present and group_name not in block_order:
                block_order.append(group_name)
    remaining_blocks = sorted(present - set(block_order))
    block_order.extend(remaining_blocks)
    return block_order


def _layout_cell_column(cell: dict[str, Any]) -> int | None:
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


def _layout_cell_position(cell: dict[str, Any]) -> tuple[int, int] | None:
    """Return a layout cell ``(row, col)`` position when both fields are integers.

    Args:
        cell: ThingsBoard layout cell payload.

    Returns:
        The integer row and column pair, or ``None`` when either coordinate is
        missing or malformed.
    """
    row = cell.get("row")
    col = _layout_cell_column(cell)
    if isinstance(row, int) and col is not None:
        return row, col
    return None


def _sorted_layout_cells(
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
    position = _layout_cell_position(cell)
    if position is None:
        return _layout_cell_column(cell) or 0, 0
    row, col = position
    return col, row


def _ordered_group_keys(
    mapping: dict[str, Any],
    grouped: dict[Any, list[Any]],
    source_cells: dict[str, dict[str, Any]],
    *,
    group_by_slope: bool,
) -> list[Any]:
    """Return present group keys in the layout-derived display order.

    Args:
        mapping: Block mapping with the canonical ``by_block`` order.
        grouped: Present groups from the generated dashboard payload.
        source_cells: Existing layout cells keyed by rendered widget title.
        group_by_slope: Whether group keys are ``(block, slope)`` tuples.

    Returns:
        Present group keys ordered by matching source layout positions first, then by
        canonical block and slope order.
    """
    present = set(grouped)
    block_order = _ordered_group_names(mapping, grouped)

    ordered: list[Any] = []
    title_to_key = {
        _group_key_title(group_key, group_by_slope=group_by_slope): group_key
        for group_key in present
    }
    for title, _cell in _sorted_layout_cells(source_cells):
        group_key = title_to_key.get(title)
        if group_key is not None and group_key not in ordered:
            ordered.append(group_key)

    if group_by_slope:
        for block in block_order:
            for slope in _SLOPE_ORDER:
                candidate = (block, slope)
                if candidate in present and candidate not in ordered:
                    ordered.append(candidate)
    else:
        for block in block_order:
            if block in present and block not in ordered:
                ordered.append(block)
    return ordered


def _exact_layout_positions(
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


def _default_layout_positions(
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


__all__ = [
    "GROUPED_WIDGET_SIZE",
    "grouped_layout_positions",
    "widget_title",
]
