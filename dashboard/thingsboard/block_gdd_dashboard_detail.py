"""Build one corrected air-and-soil GDD detail chart per vineyard block.

This direct owner binds the four slope-specific air and soil sources plus the corrected weather
reference into a stable five-line ThingsBoard card. Overview charts and dashboard layout
composition remain with their sibling owners.
"""

from __future__ import annotations

from typing import Any as _Any

from dashboard.thingsboard.block_gdd_materialization import (
    SOIL_CUMULATIVE_GDD_KEY as _SOIL_CUMULATIVE_GDD_KEY,
)
from dashboard.thingsboard.block_gdd_sources import BlockGddSources as _BlockGddSources
from dashboard.thingsboard.gdd_dashboard_series import (
    build_cumulative_gdd_line_key as _build_cumulative_gdd_line_key,
)
from dashboard.thingsboard.gdd_dashboard_widgets import (
    WEATHER_STATION_DEVICE_ID as _WEATHER_STATION_DEVICE_ID,
)
from dashboard.thingsboard.hybrid_gdd_backfill import (
    CUMULATIVE_GDD_KEY as _CUMULATIVE_GDD_KEY,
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


_SLOPE_COLORS = {
    "upslope-air": "#7b1fa2",
    "upslope-soil": "#2e7d32",
    "downslope-air": "#ef6c00",
    "downslope-soil": "#6d4c41",
    "weather": "#1565c0",
}


def block_widget_id(block: str) -> str:
    """Return the stable widget ID for one block detail card.

    Args:
        block: Canonical vineyard block name.

    Returns:
        A deterministic ThingsBoard widget identifier.
    """

    return _stable_widget_id("block-gdd", block)


def build_block_widget(
    template: _ChartWidgetTemplateParts,
    block: _BlockGddSources,
) -> dict[str, _Any]:
    """Compare one block's corrected slope air/soil GDD with ATMOS 41.

    Args:
        template: Chart widget template parts to clone.
        block: Resolved air and soil source devices for one vineyard block.

    Returns:
        A configured five-line ThingsBoard timeseries widget.
    """

    widget_id = block_widget_id(block.block)
    parts = _clone_timeseries_widget_shell(
        template.widget,
        widget_id=widget_id,
        widget_size=(12, 12),
        y_axis_label="Cumulative GDD (°F-day)",
    )
    parts.config["title"] = f"{block.block} — Corrected Air and Soil GDD"
    parts.config["useDashboardTimewindow"] = True
    parts.config["datasources"] = [
        _retarget_datasource(
            template.datasource,
            name="Upslope EM500-CO2",
            device_id=block.upslope.device_id,
            data_keys=[
                _build_cumulative_gdd_line_key(
                    template.datakey,
                    key_name=_CUMULATIVE_GDD_KEY,
                    label="Upslope air GDD (corrected)",
                    color=_SLOPE_COLORS["upslope-air"],
                    dashed=True,
                )
            ],
        ),
        _retarget_datasource(
            template.datasource,
            name=block.upslope_soil.device_name,
            device_id=block.upslope_soil.device_id,
            data_keys=[
                _build_cumulative_gdd_line_key(
                    template.datakey,
                    key_name=_SOIL_CUMULATIVE_GDD_KEY,
                    label="Upslope soil GDD (corrected)",
                    color=_SLOPE_COLORS["upslope-soil"],
                )
            ],
        ),
        _retarget_datasource(
            template.datasource,
            name="Downslope EM500-CO2",
            device_id=block.downslope.device_id,
            data_keys=[
                _build_cumulative_gdd_line_key(
                    template.datakey,
                    key_name=_CUMULATIVE_GDD_KEY,
                    label="Downslope air GDD (corrected)",
                    color=_SLOPE_COLORS["downslope-air"],
                    dashed=True,
                )
            ],
        ),
        _retarget_datasource(
            template.datasource,
            name=block.downslope_soil.device_name,
            device_id=block.downslope_soil.device_id,
            data_keys=[
                _build_cumulative_gdd_line_key(
                    template.datakey,
                    key_name=_SOIL_CUMULATIVE_GDD_KEY,
                    label="Downslope soil GDD (corrected)",
                    color=_SLOPE_COLORS["downslope-soil"],
                )
            ],
        ),
        _retarget_datasource(
            template.datasource,
            name="ATMOS 41",
            device_id=_WEATHER_STATION_DEVICE_ID,
            data_keys=[
                _build_cumulative_gdd_line_key(
                    template.datakey,
                    key_name=_CUMULATIVE_GDD_KEY,
                    label="Weather Station GDD (corrected)",
                    color=_SLOPE_COLORS["weather"],
                    dashed=True,
                )
            ],
        ),
    ]
    return parts.widget


__all__ = ["block_widget_id", "build_block_widget"]
