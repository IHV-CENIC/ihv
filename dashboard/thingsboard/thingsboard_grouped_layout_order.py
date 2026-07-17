"""Order grouped ThingsBoard dashboard widgets from source-layout policy."""

from __future__ import annotations

from typing import Any

from dashboard.thingsboard.thingsboard_grouped_layout_helpers import (
    group_key_title as _group_key_title,
    ordered_group_names as _ordered_group_names,
)
from dashboard.thingsboard.thingsboard_grouped_layout_source import (
    sorted_layout_cells as _sorted_layout_cells,
    title_to_layout_cells as _title_to_layout_cells,
)


SLOPE_ORDER = ("upslope", "downslope")


def ordered_group_keys(
    mapping: dict[str, Any],
    grouped: dict[Any, list[Any]],
    layout_dashboard: dict[str, Any] | None,
    *,
    group_by_slope: bool,
) -> list[Any]:
    """Return present group keys in the layout-derived display order.

    Args:
        mapping: Block mapping with the canonical ``by_block`` order.
        grouped: Present groups from the generated dashboard payload.
        layout_dashboard: Existing dashboard export used as the layout source.
        group_by_slope: Whether group keys are ``(block, slope)`` tuples.

    Returns:
        Present group keys ordered by matching source layout positions first, then by
        canonical block and slope order.
    """
    present = set(grouped)
    block_order = _ordered_group_names(mapping, grouped)
    cells_by_title = _title_to_layout_cells(layout_dashboard)

    ordered: list[Any] = []
    title_to_key = {
        _group_key_title(group_key, group_by_slope=group_by_slope): group_key
        for group_key in present
    }
    for title, _cell in _sorted_layout_cells(cells_by_title):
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


__all__ = ["SLOPE_ORDER", "ordered_group_keys"]
