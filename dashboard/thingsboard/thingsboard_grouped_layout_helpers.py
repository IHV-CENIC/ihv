"""Layout and ordering helpers for grouped ThingsBoard dashboards."""

from __future__ import annotations

from typing import Any

from dashboard.thingsboard.thingsboard_dashboard_helpers import (
    main_layout_widgets,
    preferred_widget_size_or_default,
    widget_titles_by_id,
)
from dashboard.thingsboard.thingsboard_soil_dashboard_helpers import widget_group_for_block

WIDGET_WIDTH = 14
WIDGET_HEIGHT = 10
SLOPE_ORDER = ("upslope", "downslope")


def ordered_group_names(
    mapping: dict[str, Any],
    grouped: dict[Any, list[Any]],
) -> list[str]:
    """Return present widget group names in canonical block-map order.

    Extracts the group name from each key in *grouped* (unwrapping slope tuples
    when ``group_by_slope`` is in use) and orders them according to the
    ``by_block`` canonical ordering, with any remaining groups appended in
    sorted order.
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
    """Return the preferred widget size from the layout source when available.

    Args:
        layout_dashboard: Existing dashboard export used as the layout source.

    Returns:
        The first dashboard-specific widget size, or this grouped dashboard module's
        default ``(WIDGET_WIDTH, WIDGET_HEIGHT)`` size.
    """
    return preferred_widget_size_or_default(layout_dashboard, (WIDGET_WIDTH, WIDGET_HEIGHT))


def sorted_source_cells(
    source_cells: dict[str, dict[str, Any]],
) -> list[tuple[str, dict[str, Any]]]:
    """Return layout cells in display order.

    Args:
        source_cells: Existing layout cells keyed by widget title.

    Returns:
        ``source_cells`` entries sorted by ThingsBoard column, then row.
    """
    return sorted(
        source_cells.items(),
        key=lambda item: _layout_cell_sort_key(item[1]),
    )


def _layout_cell_col(cell: dict[str, Any]) -> int | None:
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
    col = _layout_cell_col(cell)
    if isinstance(row, int) and col is not None:
        return row, col
    return None


def _layout_cell_sort_key(cell: dict[str, Any]) -> tuple[int, int]:
    """Return a stable display-order sort key for one layout cell.

    Args:
        cell: ThingsBoard layout cell payload.

    Returns:
        A ``(col, row)`` tuple. Missing or malformed coordinates sort as zero.
    """
    position = _layout_cell_position(cell)
    if position is None:
        return _layout_cell_col(cell) or 0, 0
    row, col = position
    return col, row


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


def group_key_title(group_key: Any, *, group_by_slope: bool) -> str:
    """Return the display title for a grouped widget key."""
    if group_by_slope:
        block, slope = group_key
        return widget_title(block, slope, group_by_slope=group_by_slope)
    return widget_title(group_key, group_by_slope=group_by_slope)


def ordered_group_keys(
    mapping: dict[str, Any],
    grouped: dict[Any, list[Any]],
    layout_dashboard: dict[str, Any] | None,
    *,
    group_by_slope: bool,
) -> list[Any]:
    """Return present group keys in the layout-derived display order."""
    present = set(grouped)
    block_order = ordered_group_names(mapping, grouped)
    cells_by_title = title_to_layout_cells(layout_dashboard)

    ordered: list[Any] = []
    title_to_key = {
        group_key_title(group_key, group_by_slope=group_by_slope): group_key
        for group_key in present
    }
    for title, _cell in sorted_source_cells(cells_by_title):
        group_key = title_to_key.get(title)
        if group_key is not None and group_key not in ordered:
            ordered.append(group_key)

    if group_by_slope:
        for block in block_order:
            for slope in SLOPE_ORDER:
                candidate = (block, slope)
                if candidate in present and candidate not in ordered:
                    ordered.append(candidate)
    else:
        for block in block_order:
            if block in present and block not in ordered:
                ordered.append(block)
    return ordered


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
        title = group_key_title(group_key, group_by_slope=group_by_slope)
        cell = source_cells.get(title)
        if not isinstance(cell, dict):
            continue
        position = _layout_cell_position(cell)
        if position is not None:
            positions[group_key] = position
    return positions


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
    default_groups = ordered_group_names(mapping, grouped)
    default_columns: list[int] = []
    column_group_order: dict[int, list[str]] = {}

    for title, cell in sorted_source_cells(source_cells):
        col = _layout_cell_col(cell)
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
                for slope in SLOPE_ORDER:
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
