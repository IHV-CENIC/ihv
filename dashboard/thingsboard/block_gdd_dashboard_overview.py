"""Build corrected block-GDD air and soil overview chart payloads.

This direct owner binds every displayed block plus the corrected ATMOS and independent KSTS
references into two full-width ThingsBoard charts. Per-block detail charts and dashboard layout
composition remain with their sibling owners.
"""

from __future__ import annotations

from typing import Any as _Any

from dashboard.thingsboard.block_gdd_materialization import (
    BLOCK_CUMULATIVE_GDD_KEY as _BLOCK_CUMULATIVE_GDD_KEY,
)
from dashboard.thingsboard.block_gdd_materialization import (
    BLOCK_SOIL_CUMULATIVE_GDD_KEY as _BLOCK_SOIL_CUMULATIVE_GDD_KEY,
)
from dashboard.thingsboard.block_gdd_sources import BlockGddSources as _BlockGddSources
from dashboard.thingsboard.gdd_dashboard_series import (
    build_cumulative_gdd_line_key as _build_cumulative_gdd_line_key,
)
from dashboard.thingsboard.gdd_dashboard_widgets import (
    NWS_REFERENCE_DEVICE_ID as _NWS_REFERENCE_DEVICE_ID,
)
from dashboard.thingsboard.gdd_dashboard_widgets import (
    WEATHER_STATION_DEVICE_ID as _WEATHER_STATION_DEVICE_ID,
)
from dashboard.thingsboard.hybrid_gdd_backfill import (
    CUMULATIVE_GDD_KEY as _CUMULATIVE_GDD_KEY,
)
from dashboard.thingsboard.ksts_archive_normalization import (
    KSTS_CUMULATIVE_GDD_KEY as _KSTS_CUMULATIVE_GDD_KEY,
)
from dashboard.thingsboard.thingsboard_dashboard_templates import (
    ChartWidgetTemplateParts as _ChartWidgetTemplateParts,
)
from dashboard.thingsboard.thingsboard_datasource_helpers import (
    clone_timeseries_widget_shell as _clone_timeseries_widget_shell,
)
from dashboard.thingsboard.thingsboard_datasource_helpers import (
    retarget_datasource as _retarget_datasource,
)
from dashboard.thingsboard.thingsboard_datasource_helpers import (
    stable_widget_id as _stable_widget_id,
)


OVERVIEW_WIDGET_ID = _stable_widget_id("block-gdd", "overview")
SOIL_OVERVIEW_WIDGET_ID = _stable_widget_id("block-gdd", "soil-overview")
_BLOCK_COLORS = {
    "B North": "#7b1fa2",
    "F": "#ef6c00",
    "Ca-Cc": "#00897b",
    "P": "#c62828",
}


def _reference_datasources(
    template: _ChartWidgetTemplateParts,
) -> list[dict[str, _Any]]:
    """Build the shared corrected-ATMOS and independent-KSTS references.

    Args:
        template: Chart widget template parts providing datasource and data-key shells.

    Returns:
        ATMOS 41 and KSTS datasource payloads in stable display order.
    """

    return [
        _retarget_datasource(
            template.datasource,
            name="ATMOS 41",
            device_id=_WEATHER_STATION_DEVICE_ID,
            data_keys=[
                _build_cumulative_gdd_line_key(
                    template.datakey,
                    key_name=_CUMULATIVE_GDD_KEY,
                    label="Corrected ATMOS 41 GDD",
                    color="#2e7d32",
                    dashed=True,
                )
            ],
        ),
        _retarget_datasource(
            template.datasource,
            name="NWS KSTS (5.43 mi)",
            device_id=_NWS_REFERENCE_DEVICE_ID,
            data_keys=[
                _build_cumulative_gdd_line_key(
                    template.datakey,
                    key_name=_KSTS_CUMULATIVE_GDD_KEY,
                    label="KSTS GDD",
                    color="#1565c0",
                    dashed=True,
                )
            ],
        ),
    ]


def _overview_widget(
    template: _ChartWidgetTemplateParts,
    sources: tuple[_BlockGddSources, ...],
    *,
    soil: bool,
) -> dict[str, _Any]:
    """Build one corrected block-average overview with shared references.

    Args:
        template: Chart widget template parts to clone.
        sources: Resolved source devices for every displayed vineyard block.
        soil: Select corrected block-soil series instead of corrected block-air series.

    Returns:
        A configured full-width ThingsBoard timeseries widget.
    """

    if soil:
        widget_id = SOIL_OVERVIEW_WIDGET_ID
        row = 14
        key_name = _BLOCK_SOIL_CUMULATIVE_GDD_KEY
        source_kind = "soil"
        title = "Corrected Block Soil GDD vs ATMOS 41 and KSTS"
    else:
        widget_id = OVERVIEW_WIDGET_ID
        row = 0
        key_name = _BLOCK_CUMULATIVE_GDD_KEY
        source_kind = "air"
        title = "Corrected Block Air GDD vs ATMOS 41 and KSTS"
    parts = _clone_timeseries_widget_shell(
        template.widget,
        widget_id=widget_id,
        widget_size=(24, 14),
        y_axis_label="Cumulative GDD (°F-day)",
        row=row,
        col=0,
    )
    parts.config["title"] = title
    parts.config["useDashboardTimewindow"] = True
    datasources = []
    for block in sources:
        source = block.upslope_soil if soil else block.upslope
        datasources.append(
            _retarget_datasource(
                template.datasource,
                name=block.block,
                device_id=source.device_id,
                data_keys=[
                    _build_cumulative_gdd_line_key(
                        template.datakey,
                        key_name=key_name,
                        label=f"{block.block} corrected block {source_kind} GDD",
                        color=_BLOCK_COLORS[block.block],
                        dashed=not soil,
                    )
                ],
            )
        )
    datasources.extend(_reference_datasources(template))
    parts.config["datasources"] = datasources
    return parts.widget


def build_overview_widgets(
    template: _ChartWidgetTemplateParts,
    sources: tuple[_BlockGddSources, ...],
) -> dict[str, dict[str, _Any]]:
    """Build both full-width corrected block-GDD overview charts.

    Args:
        template: Chart widget template parts to clone.
        sources: Resolved source devices for every displayed vineyard block.

    Returns:
        Air and soil overview widgets keyed by their stable IDs.
    """

    return {
        OVERVIEW_WIDGET_ID: _overview_widget(template, sources, soil=False),
        SOIL_OVERVIEW_WIDGET_ID: _overview_widget(template, sources, soil=True),
    }


__all__ = ["OVERVIEW_WIDGET_ID", "SOIL_OVERVIEW_WIDGET_ID", "build_overview_widgets"]
