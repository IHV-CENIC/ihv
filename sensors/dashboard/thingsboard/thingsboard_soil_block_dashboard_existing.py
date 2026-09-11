"""Reconcile soil-by-block generation with an existing ThingsBoard dashboard.

The shared dashboard reader decodes existing widget, title, layout-cell, and dimension data.
This owner resolves soil-specific stable group anchors and preserves dashboard grid settings;
new widget payloads and final layout composition remain with sibling owners.
"""

from __future__ import annotations

import copy as _copy
from typing import Any as _Any

from sensors.dashboard.thingsboard.thingsboard_dashboard_helpers import (
    DashboardLayoutSource as _DashboardLayoutSource,
)
from sensors.dashboard.thingsboard.thingsboard_soil_block_dashboard_widgets import (
    widget_id_for_block as _widget_id_for_block,
)
from sensors.dashboard.thingsboard.thingsboard_soil_dashboard_helpers import (
    member_blocks_for_widget_group as _member_blocks_for_widget_group,
)


def preserve_existing_layout_settings(
    main_layout: dict[str, _Any],
    layout_source: _DashboardLayoutSource,
) -> None:
    """Copy non-widget main-layout settings from an existing dashboard.

    Args:
        main_layout: Generated dashboard main layout to update in place.
        layout_source: Shared existing-dashboard projection supplying the main layout.

    Returns:
        ``None``. Non-widget layout settings are copied into ``main_layout`` in place.
    """

    existing_main_layout = layout_source.main_layout
    if not isinstance(existing_main_layout, dict):
        return
    for key, value in existing_main_layout.items():
        if key != "widgets":
            main_layout[key] = _copy.deepcopy(value)


def _existing_widget_id_for_name(
    name: str,
    *,
    existing_widget_ids: set[str],
    title_to_widget_id: dict[str, str],
) -> str | None:
    """Return an existing widget ID that matches one rendered widget name.

    Args:
        name: Widget title or block/group name to resolve.
        existing_widget_ids: Existing widget IDs from dashboard and layout maps.
        title_to_widget_id: Existing widget IDs keyed by widget title.

    Returns:
        The ID matched by title or deterministic generation, or ``None`` when absent.
    """

    exact_id = title_to_widget_id.get(name)
    if isinstance(exact_id, str):
        return exact_id
    generated_id = _widget_id_for_block(name)
    if generated_id in existing_widget_ids:
        return generated_id
    return None


def existing_widget_id_for_group(
    group_name: str,
    *,
    existing_widget_ids: set[str],
    title_to_widget_id: dict[str, str],
) -> str | None:
    """Pick the existing widget ID that should anchor one rendered group.

    Grouped dashboards preserve layout by first matching the rendered group name, then matching
    any concrete block names represented by that group.

    Args:
        group_name: Rendered block-group title for the generated widget.
        existing_widget_ids: Existing widget IDs from dashboard and layout maps.
        title_to_widget_id: Existing widget IDs keyed by widget title.

    Returns:
        The widget ID that should provide the widget/layout anchor, or ``None`` when absent.
    """

    existing_id = _existing_widget_id_for_name(
        group_name,
        existing_widget_ids=existing_widget_ids,
        title_to_widget_id=title_to_widget_id,
    )
    if existing_id is not None:
        return existing_id
    for block in _member_blocks_for_widget_group(group_name):
        if block == group_name:
            continue
        existing_id = _existing_widget_id_for_name(
            block,
            existing_widget_ids=existing_widget_ids,
            title_to_widget_id=title_to_widget_id,
        )
        if existing_id is not None:
            return existing_id
    return None


__all__ = [
    "existing_widget_id_for_group",
    "preserve_existing_layout_settings",
]
