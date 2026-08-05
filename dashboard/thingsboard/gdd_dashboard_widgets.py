"""Build widgets and layout cells for the Growing Degree Days dashboard.

Chart-series keys, post-processing, and axis policy live in
:mod:`dashboard.thingsboard.gdd_dashboard_series`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dashboard.thingsboard.gdd_dashboard_series import (
    ATMOS_AVAILABLE_YEAR_POST_FUNC as _ATMOS_AVAILABLE_YEAR_POST_FUNC,
    SEASON_TEMPERATURE_POST_FUNC as _SEASON_TEMPERATURE_POST_FUNC,
    build_gdd_data_key as _build_gdd_data_key,
    build_post_processed_temperature_key as _build_temperature_data_key,
    configure_gdd_axes as _configure_gdd_axes,
)
from dashboard.thingsboard.gdd_multi_year_widget import (
    dashboard_widget as multi_year_dashboard_widget,
)
from dashboard.thingsboard.gdd_year_selector_widget import dashboard_widget
from dashboard.thingsboard.hybrid_gdd_backfill import (
    CUMULATIVE_GDD_KEY,
    DAILY_GDD_KEY,
)
from dashboard.thingsboard.ksts_archive_normalization import (
    KSTS_CUMULATIVE_GDD_KEY,
    KSTS_DAILY_GDD_KEY,
)
from dashboard.thingsboard.thingsboard_datasource_helpers import (
    clone_layout_cell,
    clone_timeseries_widget_shell,
    retarget_datasource,
    stable_widget_id,
)
from dashboard.thingsboard.thingsboard_generated_dashboard_helpers import (
    ChartWidgetTemplateParts,
)


WEATHER_STATION_DEVICE_ID = "a4302a80-afca-11f0-b774-495d95d2e440"
NWS_REFERENCE_DEVICE_ID = "30ce38f0-8b72-11f1-8f07-39f8212df08f"
GDD_WIDGET_ID = stable_widget_id("growing-degree-days", "seasonal-gdd")
TEMPERATURE_WIDGET_ID = stable_widget_id("growing-degree-days", "daily-mean-temperature")
GDD_YEAR_SELECTOR_WIDGET_ID = stable_widget_id(
    "growing-degree-days", "seasonal-gdd-year-selector"
)
TEMPERATURE_YEAR_SELECTOR_WIDGET_ID = stable_widget_id(
    "growing-degree-days", "daily-mean-temperature-year-selector"
)
MULTI_YEAR_WIDGET_ID = stable_widget_id("growing-degree-days", "multi-year-comparison")
DAY_MS = 86_400_000
SEASON_YEAR = 2026
SEASON_START_MONTH = 1
SEASON_END_MONTH = 9
TIMEZONE = "America/Los_Angeles"


@dataclass(frozen=True)
class GddDashboardContent:
    """Widget and layout maps ready for generated-dashboard replacement.

    Attributes:
        widgets: Dashboard widget payloads keyed by their stable widget IDs.
        layouts: Matching main-layout cells keyed by the same widget IDs.
    """

    widgets: dict[str, Any]
    layouts: dict[str, Any]


def _gdd_widget(template: ChartWidgetTemplateParts) -> dict[str, Any]:
    """Build daily bars plus corrected ATMOS and independent KSTS curves.

    Args:
        template: Chart widget, layout, datasource, and data-key template parts.

    Returns:
        A configured ThingsBoard timeseries widget.
    """
    parts = clone_timeseries_widget_shell(
        template.widget,
        widget_id=GDD_WIDGET_ID,
        widget_size=(24, 14),
        y_axis_label="Growing degree days",
        row=0,
        col=0,
    )
    parts.config["title"] = "Growing Degree Days — base 50 °F (Jan 1–Sep 30)"
    parts.config["useDashboardTimewindow"] = True
    corrected_atmos = _build_gdd_data_key(
        template.datakey,
        key_name=CUMULATIVE_GDD_KEY,
        label="Corrected ATMOS cumulative GDD",
        color="#2e7d32",
        axis_id="seasonalGdd",
        chart_type="line",
        post_func_body=_ATMOS_AVAILABLE_YEAR_POST_FUNC,
    )
    corrected_atmos_daily = _build_gdd_data_key(
        template.datakey,
        key_name=DAILY_GDD_KEY,
        label="Corrected ATMOS daily GDD",
        color="#f9a825",
        axis_id="dailyGdd",
        chart_type="bar",
        post_func_body=_ATMOS_AVAILABLE_YEAR_POST_FUNC,
    )
    ksts_cumulative = _build_gdd_data_key(
        template.datakey,
        key_name=KSTS_CUMULATIVE_GDD_KEY,
        label="KSTS cumulative GDD",
        color="#1565c0",
        axis_id="seasonalGdd",
        chart_type="line",
    )
    ksts_daily = _build_gdd_data_key(
        template.datakey,
        key_name=KSTS_DAILY_GDD_KEY,
        label="KSTS daily GDD",
        color="#90caf9",
        axis_id="dailyGdd",
        chart_type="bar",
    )
    parts.config["datasources"] = [
        retarget_datasource(
            template.datasource,
            name="ATMOS 41",
            device_id=WEATHER_STATION_DEVICE_ID,
            data_keys=[corrected_atmos, corrected_atmos_daily],
        ),
        retarget_datasource(
            template.datasource,
            name="NWS KSTS (5.43 mi)",
            device_id=NWS_REFERENCE_DEVICE_ID,
            data_keys=[ksts_cumulative, ksts_daily],
        ),
    ]
    _configure_gdd_axes(parts.config)
    return parts.widget


def _temperature_widget(template: ChartWidgetTemplateParts) -> dict[str, Any]:
    """Build the daily temperature input chart used to audit the GDD curve.

    Args:
        template: Chart widget, layout, datasource, and data-key template parts.

    Returns:
        A configured ThingsBoard timeseries widget.
    """
    parts = clone_timeseries_widget_shell(
        template.widget,
        widget_id=TEMPERATURE_WIDGET_ID,
        widget_size=(24, 10),
        y_axis_label="Daily mean air temperature",
        row=14,
        col=0,
    )
    parts.config["title"] = "Daily Mean Air Temperature (GDD input)"
    parts.config["useDashboardTimewindow"] = True
    temperature = _build_temperature_data_key(
        template.datakey,
        label="Daily mean air temperature",
        color="#ef5350",
        units="°C",
        post_func_body=_SEASON_TEMPERATURE_POST_FUNC,
        axis_id="default",
        chart_type="line",
    )
    nws_temperature = _build_temperature_data_key(
        template.datakey,
        label="KSTS daily mean (5.43 mi)",
        color="#1565c0",
        units="°C",
        post_func_body=_SEASON_TEMPERATURE_POST_FUNC,
        axis_id="default",
        chart_type="line",
    )
    parts.config["datasources"] = [
        retarget_datasource(
            template.datasource,
            name="ATMOS 41",
            device_id=WEATHER_STATION_DEVICE_ID,
            data_keys=[temperature],
        ),
        retarget_datasource(
            template.datasource,
            name="NWS KSTS (5.43 mi)",
            device_id=NWS_REFERENCE_DEVICE_ID,
            data_keys=[nws_temperature],
        ),
    ]
    return parts.widget


def _multi_year_widget(template: ChartWidgetTemplateParts) -> dict[str, Any]:
    """Build the fixed-window annual cumulative GDD overlay card.

    Args:
        template: Chart widget, layout, datasource, and data-key template parts.

    Returns:
        A configured tenant-owned multi-year comparison widget.
    """
    ksts_cumulative = _build_gdd_data_key(
        template.datakey,
        key_name=KSTS_CUMULATIVE_GDD_KEY,
        label="KSTS cumulative GDD",
        color="#1565c0",
        axis_id="default",
        chart_type="line",
    )
    corrected_atmos = _build_gdd_data_key(
        template.datakey,
        key_name=CUMULATIVE_GDD_KEY,
        label="Corrected ATMOS cumulative GDD",
        color="#2e7d32",
        axis_id="default",
        chart_type="line",
    )
    datasources = [
        retarget_datasource(
            template.datasource,
            name="NWS KSTS (5.43 mi)",
            device_id=NWS_REFERENCE_DEVICE_ID,
            data_keys=[ksts_cumulative],
        ),
        retarget_datasource(
            template.datasource,
            name="ATMOS 41",
            device_id=WEATHER_STATION_DEVICE_ID,
            data_keys=[corrected_atmos],
        ),
    ]
    return multi_year_dashboard_widget(
        widget_id=MULTI_YEAR_WIDGET_ID,
        datasources=datasources,
    )


def build_gdd_dashboard_content(
    template: ChartWidgetTemplateParts,
) -> GddDashboardContent:
    """Build the complete GDD widget and placement maps from one chart template.

    The returned maps share stable widget IDs and can be passed directly to
    ``replace_generated_dashboard_widgets``.

    Args:
        template: Chart widget, layout, datasource, and data-key template parts.

    Returns:
        The generated widgets and their matching main-layout cells.

    Raises:
        ValueError: If required widget, data-key, or axis settings are missing from the
            template.
    """
    widgets = {
        TEMPERATURE_WIDGET_ID: _temperature_widget(template),
        TEMPERATURE_YEAR_SELECTOR_WIDGET_ID: dashboard_widget(
            widget_id=TEMPERATURE_YEAR_SELECTOR_WIDGET_ID,
            row=14,
            col=17,
            size_x=7,
            size_y=2,
            compact=True,
        ),
        GDD_WIDGET_ID: _gdd_widget(template),
        GDD_YEAR_SELECTOR_WIDGET_ID: dashboard_widget(
            widget_id=GDD_YEAR_SELECTOR_WIDGET_ID,
            row=0,
            col=17,
            size_x=7,
            size_y=2,
            compact=True,
        ),
        MULTI_YEAR_WIDGET_ID: _multi_year_widget(template),
    }
    layouts = {
        GDD_WIDGET_ID: clone_layout_cell(
            template.layout,
            widget_size=(24, 14),
            row=0,
            col=0,
        ),
        GDD_YEAR_SELECTOR_WIDGET_ID: {
            "sizeX": 7,
            "sizeY": 2,
            "mobileHeight": None,
            "row": 0,
            "col": 17,
        },
        TEMPERATURE_WIDGET_ID: clone_layout_cell(
            template.layout,
            widget_size=(24, 10),
            row=14,
            col=0,
        ),
        TEMPERATURE_YEAR_SELECTOR_WIDGET_ID: {
            "sizeX": 7,
            "sizeY": 2,
            "mobileHeight": None,
            "row": 14,
            "col": 17,
        },
        MULTI_YEAR_WIDGET_ID: clone_layout_cell(
            template.layout,
            widget_size=(24, 13),
            row=24,
            col=0,
        ),
    }
    return GddDashboardContent(widgets=widgets, layouts=layouts)


__all__ = [
    "DAY_MS",
    "GDD_YEAR_SELECTOR_WIDGET_ID",
    "GDD_WIDGET_ID",
    "GddDashboardContent",
    "MULTI_YEAR_WIDGET_ID",
    "NWS_REFERENCE_DEVICE_ID",
    "SEASON_END_MONTH",
    "SEASON_START_MONTH",
    "SEASON_YEAR",
    "TEMPERATURE_WIDGET_ID",
    "TEMPERATURE_YEAR_SELECTOR_WIDGET_ID",
    "TIMEZONE",
    "WEATHER_STATION_DEVICE_ID",
    "build_gdd_dashboard_content",
]
