"""Group naming and title helpers for grouped ThingsBoard dashboards."""

from __future__ import annotations

from typing import Any

from sensors.dashboard.thingsboard.thingsboard_soil_dashboard_helpers import (
    widget_group_for_block,
)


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
