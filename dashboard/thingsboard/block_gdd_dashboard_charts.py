"""Build block-GDD overview and per-block ThingsBoard chart payloads.

This module owns stable chart IDs, line styling, datasource binding, and chart
titles. Dashboard layout and static explanatory content live in the sibling
composition and guide modules.
"""

from __future__ import annotations

from typing import Any

from dashboard.thingsboard.block_gdd_materialization import (
    BLOCK_CUMULATIVE_GDD_KEY,
    BLOCK_SOIL_CUMULATIVE_GDD_KEY,
    SOIL_CUMULATIVE_GDD_KEY,
)
from dashboard.thingsboard.block_gdd_sources import BlockGddSources
from dashboard.thingsboard.gdd_dashboard_series import build_gdd_data_key
from dashboard.thingsboard.gdd_dashboard_widgets import (
    NWS_REFERENCE_DEVICE_ID,
    WEATHER_STATION_DEVICE_ID,
)
from dashboard.thingsboard.hybrid_gdd_backfill import CUMULATIVE_GDD_KEY
from dashboard.thingsboard.ksts_archive_normalization import (
    KSTS_CUMULATIVE_GDD_KEY,
)
from dashboard.thingsboard.thingsboard_datasource_helpers import (
    clone_timeseries_widget_shell,
    retarget_datasource,
    stable_widget_id,
)
from dashboard.thingsboard.thingsboard_dashboard_templates import (
    ChartWidgetTemplateParts as _ChartWidgetTemplateParts,
)


OVERVIEW_WIDGET_ID = stable_widget_id("block-gdd", "overview")
SOIL_OVERVIEW_WIDGET_ID = stable_widget_id("block-gdd", "soil-overview")
BLOCK_COLORS = {
    "B North": "#7b1fa2",
    "F": "#ef6c00",
    "Ca-Cc": "#00897b",
    "P": "#c62828",
}
SLOPE_COLORS = {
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

    return stable_widget_id("block-gdd", block)


def _line_key(
    template: dict[str, Any],
    *,
    key_name: str,
    label: str,
    color: str,
    dashed: bool = False,
) -> dict[str, Any]:
    """Build one cumulative-GDD chart line from a template data key.

    Args:
        template: ThingsBoard data-key template to clone.
        key_name: Telemetry key read by the chart line.
        label: User-visible legend label.
        color: CSS color used to render the line.
        dashed: Whether to distinguish the line as air-derived.

    Returns:
        A detached ThingsBoard data-key payload.

    Raises:
        ValueError: If the template lacks line-chart settings.
    """

    data_key = build_gdd_data_key(
        template,
        key_name=key_name,
        label=label,
        color=color,
        axis_id="default",
        chart_type="line",
    )
    line_settings = data_key["settings"].get("lineSettings")
    if not isinstance(line_settings, dict):
        raise ValueError("Block GDD line-chart template has no lineSettings object")
    line_settings["lineType"] = "dashed" if dashed else "solid"
    data_key["settings"].pop("lineType", None)
    return data_key


def _reference_datasources(
    template: _ChartWidgetTemplateParts,
) -> list[dict[str, Any]]:
    """Build the shared corrected-ATMOS and independent-KSTS references.

    Args:
        template: Chart widget template parts providing datasource and data-key shells.

    Returns:
        ATMOS 41 and KSTS datasource payloads in stable display order.
    """

    return [
        retarget_datasource(
            template.datasource,
            name="ATMOS 41",
            device_id=WEATHER_STATION_DEVICE_ID,
            data_keys=[
                _line_key(
                    template.datakey,
                    key_name=CUMULATIVE_GDD_KEY,
                    label="Corrected ATMOS 41 GDD",
                    color="#2e7d32",
                    dashed=True,
                )
            ],
        ),
        retarget_datasource(
            template.datasource,
            name="NWS KSTS (5.43 mi)",
            device_id=NWS_REFERENCE_DEVICE_ID,
            data_keys=[
                _line_key(
                    template.datakey,
                    key_name=KSTS_CUMULATIVE_GDD_KEY,
                    label="KSTS GDD",
                    color="#1565c0",
                    dashed=True,
                )
            ],
        ),
    ]


def _overview_widget(
    template: _ChartWidgetTemplateParts,
    sources: tuple[BlockGddSources, ...],
    *,
    soil: bool,
) -> dict[str, Any]:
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
        key_name = BLOCK_SOIL_CUMULATIVE_GDD_KEY
        source_kind = "soil"
        title = "Corrected Block Soil GDD vs ATMOS 41 and KSTS"
    else:
        widget_id = OVERVIEW_WIDGET_ID
        row = 0
        key_name = BLOCK_CUMULATIVE_GDD_KEY
        source_kind = "air"
        title = "Corrected Block Air GDD vs ATMOS 41 and KSTS"
    parts = clone_timeseries_widget_shell(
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
            retarget_datasource(
                template.datasource,
                name=block.block,
                device_id=source.device_id,
                data_keys=[
                    _line_key(
                        template.datakey,
                        key_name=key_name,
                        label=f"{block.block} corrected block {source_kind} GDD",
                        color=BLOCK_COLORS[block.block],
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
    sources: tuple[BlockGddSources, ...],
) -> dict[str, dict[str, Any]]:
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


def build_block_widget(
    template: _ChartWidgetTemplateParts,
    block: BlockGddSources,
) -> dict[str, Any]:
    """Compare one block's corrected slope air/soil GDD with ATMOS 41.

    Args:
        template: Chart widget template parts to clone.
        block: Resolved air and soil source devices for one vineyard block.

    Returns:
        A configured five-line ThingsBoard timeseries widget.
    """

    widget_id = block_widget_id(block.block)
    parts = clone_timeseries_widget_shell(
        template.widget,
        widget_id=widget_id,
        widget_size=(12, 12),
        y_axis_label="Cumulative GDD (°F-day)",
    )
    parts.config["title"] = f"{block.block} — Corrected Air and Soil GDD"
    parts.config["useDashboardTimewindow"] = True
    parts.config["datasources"] = [
        retarget_datasource(
            template.datasource,
            name="Upslope EM500-CO2",
            device_id=block.upslope.device_id,
            data_keys=[
                _line_key(
                    template.datakey,
                    key_name=CUMULATIVE_GDD_KEY,
                    label="Upslope air GDD (corrected)",
                    color=SLOPE_COLORS["upslope-air"],
                    dashed=True,
                )
            ],
        ),
        retarget_datasource(
            template.datasource,
            name=block.upslope_soil.device_name,
            device_id=block.upslope_soil.device_id,
            data_keys=[
                _line_key(
                    template.datakey,
                    key_name=SOIL_CUMULATIVE_GDD_KEY,
                    label="Upslope soil GDD (corrected)",
                    color=SLOPE_COLORS["upslope-soil"],
                )
            ],
        ),
        retarget_datasource(
            template.datasource,
            name="Downslope EM500-CO2",
            device_id=block.downslope.device_id,
            data_keys=[
                _line_key(
                    template.datakey,
                    key_name=CUMULATIVE_GDD_KEY,
                    label="Downslope air GDD (corrected)",
                    color=SLOPE_COLORS["downslope-air"],
                    dashed=True,
                )
            ],
        ),
        retarget_datasource(
            template.datasource,
            name=block.downslope_soil.device_name,
            device_id=block.downslope_soil.device_id,
            data_keys=[
                _line_key(
                    template.datakey,
                    key_name=SOIL_CUMULATIVE_GDD_KEY,
                    label="Downslope soil GDD (corrected)",
                    color=SLOPE_COLORS["downslope-soil"],
                )
            ],
        ),
        retarget_datasource(
            template.datasource,
            name="ATMOS 41",
            device_id=WEATHER_STATION_DEVICE_ID,
            data_keys=[
                _line_key(
                    template.datakey,
                    key_name=CUMULATIVE_GDD_KEY,
                    label="Weather Station GDD (corrected)",
                    color=SLOPE_COLORS["weather"],
                    dashed=True,
                )
            ],
        ),
    ]
    return parts.widget


__all__ = [
    "OVERVIEW_WIDGET_ID",
    "SOIL_OVERVIEW_WIDGET_ID",
    "block_widget_id",
    "build_block_widget",
    "build_overview_widgets",
]
