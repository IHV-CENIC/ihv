"""Reconcile soil-by-block generation with an existing ThingsBoard dashboard.

This owner decodes existing widget and layout maps, resolves stable group anchors, and
preserves dashboard-specific grid settings and widget dimensions. New widget payloads and
final layout composition remain with sibling owners.
"""

from __future__ import annotations

import copy as _copy
from dataclasses import dataclass as _dataclass
from typing import Any as _Any

from dashboard.thingsboard.thingsboard_dashboard_helpers import (
    dashboard_widgets as _dashboard_widgets,
)
from dashboard.thingsboard.thingsboard_dashboard_helpers import (
    main_layout_from_dashboard as _main_layout_from_dashboard,
)
from dashboard.thingsboard.thingsboard_dashboard_helpers import (
    main_layout_widgets as _main_layout_widgets,
)
from dashboard.thingsboard.thingsboard_dashboard_helpers import (
    preferred_widget_size_or_default as _preferred_widget_size_or_default,
)
from dashboard.thingsboard.thingsboard_dashboard_helpers import (
    widget_titles_by_id as _widget_titles_by_id,
)
from dashboard.thingsboard.thingsboard_soil_block_dashboard_widgets import (
    widget_id_for_block as _widget_id_for_block,
)
from dashboard.thingsboard.thingsboard_soil_dashboard_helpers import (
    member_blocks_for_widget_group as _member_blocks_for_widget_group,
)


_DEFAULT_WIDGET_SIZE = (24, 5)


@_dataclass(frozen=True)
class ExistingDashboardMaps:
    """Hold existing widgets and their layout/title lookup indexes.

    Attributes:
        widgets: Existing dashboard widget payloads keyed by widget ID.
        layout_cells: Existing main-layout cells keyed by widget ID.
        title_to_widget_id: Existing widget IDs keyed by rendered title.
    """

    widgets: dict[str, _Any]
    layout_cells: dict[str, _Any]
    title_to_widget_id: dict[str, str]


def preserve_existing_layout_settings(
    main_layout: dict[str, _Any],
    existing_dashboard: dict[str, _Any] | None,
) -> None:
    """Copy non-widget main-layout settings from an existing dashboard.

    Args:
        main_layout: Generated dashboard main layout to update in place.
        existing_dashboard: Optional dashboard export whose grid settings should be preserved.
    """

    existing_main_layout = _main_layout_from_dashboard(existing_dashboard)
    if not isinstance(existing_main_layout, dict):
        return
    for key, value in existing_main_layout.items():
        if key != "widgets":
            main_layout[key] = _copy.deepcopy(value)


def existing_dashboard_maps(
    existing_dashboard: dict[str, _Any] | None,
) -> ExistingDashboardMaps:
    """Decode widget, layout, and title indexes from an existing dashboard.

    Args:
        existing_dashboard: Dashboard export used to preserve widget IDs and layout cells.

    Returns:
        Existing dashboard maps. Missing or malformed sections become empty maps.
    """

    widgets = _dashboard_widgets(existing_dashboard)
    layout_cells = _main_layout_widgets(existing_dashboard)
    title_to_widget_id = {
        title: widget_id
        for widget_id, title in _widget_titles_by_id(existing_dashboard).items()
    }
    return ExistingDashboardMaps(
        widgets=widgets,
        layout_cells=layout_cells,
        title_to_widget_id=title_to_widget_id,
    )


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


def preferred_widget_size(existing_dashboard: dict[str, _Any] | None) -> tuple[int, int]:
    """Return the existing dashboard's preferred widget size or the soil default.

    Args:
        existing_dashboard: Existing dashboard export used to preserve layout sizing.

    Returns:
        The first dashboard-specific widget size, or ``(24, 5)`` when unavailable.
    """

    return _preferred_widget_size_or_default(existing_dashboard, _DEFAULT_WIDGET_SIZE)


__all__ = [
    "ExistingDashboardMaps",
    "existing_dashboard_maps",
    "existing_widget_id_for_group",
    "preferred_widget_size",
    "preserve_existing_layout_settings",
]
