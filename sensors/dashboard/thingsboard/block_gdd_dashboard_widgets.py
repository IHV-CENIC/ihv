"""Compose block-GDD chart and guide payloads with matching dashboard layout."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sensors.dashboard.thingsboard.block_gdd_dashboard_detail import (
    block_widget_id as _block_widget_id,
)
from sensors.dashboard.thingsboard.block_gdd_dashboard_detail import (
    build_block_widget as _build_block_widget,
)
from sensors.dashboard.thingsboard.block_gdd_dashboard_guide import (
    CORRECTION_GUIDE_WIDGET_ID as _CORRECTION_GUIDE_WIDGET_ID,
    build_correction_guide_widget as _build_correction_guide_widget,
)
from sensors.dashboard.thingsboard.block_gdd_dashboard_overview import (
    OVERVIEW_WIDGET_ID as _OVERVIEW_WIDGET_ID,
)
from sensors.dashboard.thingsboard.block_gdd_dashboard_overview import (
    SOIL_OVERVIEW_WIDGET_ID as _SOIL_OVERVIEW_WIDGET_ID,
)
from sensors.dashboard.thingsboard.block_gdd_dashboard_overview import (
    build_overview_widgets as _build_overview_widgets,
)
from sensors.thingsboard.block_gdd_sources import BlockGddSources
from sensors.dashboard.thingsboard.thingsboard_dashboard_templates import (
    ChartWidgetTemplateParts as _ChartWidgetTemplateParts,
)
from sensors.dashboard.thingsboard.thingsboard_widget_shells import clone_layout_cell


@dataclass(frozen=True)
class BlockGddDashboardContent:
    """Collect generated widgets and their matching main-layout cells.

    Attributes:
        widgets: Dashboard widget payloads keyed by stable widget ID.
        layouts: Main-layout cells keyed by the same widget IDs.
    """

    widgets: dict[str, Any]
    layouts: dict[str, Any]


def build_block_gdd_dashboard_content(
    template: _ChartWidgetTemplateParts,
    sources: tuple[BlockGddSources, ...],
) -> BlockGddDashboardContent:
    """Build two overviews, per-block charts, and the correction guide.

    Args:
        template: Chart widget, layout, datasource, and data-key template parts.
        sources: Resolved source devices for every displayed vineyard block.

    Returns:
        Widget and layout maps ready for generated-dashboard replacement.
    """

    widgets = _build_overview_widgets(template, sources)
    layouts = {
        _OVERVIEW_WIDGET_ID: clone_layout_cell(
            template.layout,
            widget_size=(24, 14),
            row=0,
            col=0,
        ),
        _SOIL_OVERVIEW_WIDGET_ID: clone_layout_cell(
            template.layout,
            widget_size=(24, 14),
            row=14,
            col=0,
        ),
    }
    for index, block in enumerate(sources):
        widget_id = _block_widget_id(block.block)
        widgets[widget_id] = _build_block_widget(template, block)
        layouts[widget_id] = clone_layout_cell(
            template.layout,
            widget_size=(12, 12),
            row=28 + (index // 2) * 12,
            col=(index % 2) * 12,
        )
    widgets[_CORRECTION_GUIDE_WIDGET_ID] = _build_correction_guide_widget()
    layouts[_CORRECTION_GUIDE_WIDGET_ID] = clone_layout_cell(
        template.layout,
        widget_size=(24, 7),
        row=52,
        col=0,
    )
    return BlockGddDashboardContent(widgets=widgets, layouts=layouts)


__all__ = [
    "BlockGddDashboardContent",
    "build_block_gdd_dashboard_content",
]
