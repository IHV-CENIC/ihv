"""Assemble ThingsBoard payloads for the multi-year GDD comparison widget.

This module owns default settings, the tenant widget-type descriptor, and generated
dashboard instance. Fixed subscriptions live in
:mod:`sensors.dashboard.thingsboard.gdd.dashboard_timewindow`. HTML and CSS live in
:mod:`sensors.dashboard.thingsboard.gdd.multi_year_template`; the JavaScript rendering
lifecycle lives in :mod:`sensors.dashboard.thingsboard.gdd.multi_year_controller`.
"""

from __future__ import annotations

import copy
from typing import Any

from sensors.thingsboard.gdd_daily_contract import (
    ATMOS_GDD_SEASON_YEARS,
    FIRST_GDD_SEASON_YEAR,
    LATEST_GDD_SEASON_YEAR,
)
from sensors.dashboard.thingsboard.gdd.dashboard_timewindow import (
    comparison_timewindow as _comparison_timewindow,
)
from sensors.dashboard.thingsboard.gdd.multi_year_controller import (
    CONTROLLER_SCRIPT as _CONTROLLER_SCRIPT,
)
from sensors.dashboard.thingsboard.gdd.multi_year_template import (
    TEMPLATE_CSS as _TEMPLATE_CSS,
    TEMPLATE_HTML as _TEMPLATE_HTML,
)
from sensors.dashboard.thingsboard.widget_type_payloads import WidgetTypeDefinition


WIDGET_FQN = "ihv_gdd_multi_year_comparison"
WIDGET_TYPE_FULL_FQN = f"tenant.{WIDGET_FQN}"
WIDGET_NAME = "IHV multi-year GDD comparison"


def default_widget_config(
    *,
    datasources: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Return the default multi-year comparison widget configuration.

    Args:
        datasources: Optional ThingsBoard datasource payloads to clone into the
            configuration.

    Returns:
        A detached widget configuration with fixed history and annual styling.
    """
    return {
        "datasources": copy.deepcopy(datasources or []),
        "timewindow": _comparison_timewindow(),
        "showTitle": True,
        "backgroundColor": "rgba(0, 0, 0, 0)",
        "color": "rgba(0, 0, 0, 0.87)",
        "padding": "12px",
        "settings": {
            "startYear": FIRST_GDD_SEASON_YEAR,
            "endYear": LATEST_GDD_SEASON_YEAR,
            "atmosYears": list(ATMOS_GDD_SEASON_YEARS),
            "yearColors": {
                "2020": "#8e24aa",
                "2021": "#3949ab",
                "2022": "#00897b",
                "2023": "#7cb342",
                "2024": "#f9a825",
                "2025": "#ef6c00",
                "2026": "#1565c0",
            },
        },
        "title": "Multi-year Cumulative GDD Comparison",
        "dropShadow": True,
        "enableFullscreen": True,
        "widgetStyle": {},
        "titleStyle": {"fontSize": "16px", "fontWeight": 400},
        "useDashboardTimewindow": False,
        "showLegend": False,
        "actions": {},
    }


WIDGET_TYPE_DEFINITION = WidgetTypeDefinition(
    fqn=WIDGET_FQN,
    name=WIDGET_NAME,
    description=(
        "Overlays January 1 through September 30 cumulative KSTS GDD for every "
        "available year and corrected ATMOS GDD where vineyard data exists."
    ),
    descriptor_type="timeseries",
    size_x=24,
    size_y=13,
    template_html=_TEMPLATE_HTML,
    template_css=_TEMPLATE_CSS,
    controller_script=_CONTROLLER_SCRIPT,
    default_config_factory=default_widget_config,
    tags=("gdd", "comparison", "timeseries", "year"),
)


def dashboard_widget(
    *,
    widget_id: str,
    datasources: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build one configured multi-year comparison dashboard widget.

    Args:
        widget_id: Stable widget identifier written into the dashboard payload.
        datasources: ThingsBoard datasource payloads for KSTS and corrected ATMOS.

    Returns:
        A fixed-size dashboard widget using the independent comparison timewindow.
    """
    return {
        "typeFullFqn": WIDGET_TYPE_FULL_FQN,
        "type": "timeseries",
        "sizeX": 24,
        "sizeY": 13,
        "row": 27,
        "col": 0,
        "id": widget_id,
        "config": default_widget_config(datasources=datasources),
    }


__all__ = [
    "WIDGET_FQN",
    "WIDGET_NAME",
    "WIDGET_TYPE_DEFINITION",
    "WIDGET_TYPE_FULL_FQN",
    "dashboard_widget",
    "default_widget_config",
]
