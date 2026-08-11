"""Reuse exact ThingsBoard grid positions for matching grouped widgets."""

from __future__ import annotations

from typing import Any

from dashboard.thingsboard.thingsboard_grouped_layout_helpers import (
    group_key_title as _group_key_title,
)
from dashboard.thingsboard.thingsboard_grouped_layout_source import (
    layout_cell_position as _layout_cell_position,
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


__all__ = ["exact_layout_positions"]
