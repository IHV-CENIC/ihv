"""Assemble ThingsBoard payloads for the multi-year GDD comparison widget.

This module owns the fixed comparison subscription, default settings, tenant
widget-type descriptor, and generated dashboard instance. HTML and CSS live in
:mod:`dashboard.thingsboard.gdd_multi_year_template`; the JavaScript rendering
lifecycle lives in :mod:`dashboard.thingsboard.gdd_multi_year_controller`.
"""

from __future__ import annotations

import copy
import json
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from dashboard.thingsboard.gdd_multi_year_controller import (
    CONTROLLER_SCRIPT as _CONTROLLER_SCRIPT,
)
from dashboard.thingsboard.gdd_multi_year_template import (
    TEMPLATE_CSS as _TEMPLATE_CSS,
    TEMPLATE_HTML as _TEMPLATE_HTML,
)


WIDGET_FQN = "ihv_gdd_multi_year_comparison"
WIDGET_TYPE_FULL_FQN = f"tenant.{WIDGET_FQN}"
WIDGET_NAME = "IHV multi-year GDD comparison"
START_YEAR = 2020
END_YEAR = 2026
TIMEZONE_NAME = "America/Los_Angeles"
TIMEZONE = ZoneInfo(TIMEZONE_NAME)
DAY_MS = 86_400_000


def comparison_timewindow() -> dict[str, Any]:
    """Return the fixed subscription covering every comparison season.

    Returns:
        A ThingsBoard history timewindow from January 1 of ``START_YEAR``
        through September 30 of ``END_YEAR`` with unaggregated telemetry.
    """
    start = datetime(START_YEAR, 1, 1, tzinfo=TIMEZONE)
    end = datetime(END_YEAR, 10, 1, tzinfo=TIMEZONE)
    return {
        "hideAggregation": True,
        "hideAggInterval": True,
        "hideTimezone": True,
        "selectedTab": 1,
        "realtime": {
            "realtimeType": 0,
            "interval": DAY_MS,
            "timewindowMs": DAY_MS,
            "quickInterval": "CURRENT_DAY",
            "hideInterval": True,
            "hideLastInterval": True,
            "hideQuickInterval": True,
        },
        "history": {
            "historyType": 1,
            "interval": DAY_MS,
            "timewindowMs": DAY_MS,
            "fixedTimewindow": {
                "startTimeMs": int(start.timestamp() * 1000),
                "endTimeMs": int(end.timestamp() * 1000) - 1,
            },
            "quickInterval": "CURRENT_DAY",
            "hideInterval": True,
            "hideLastInterval": True,
            "hideFixedInterval": True,
            "hideQuickInterval": True,
        },
        "aggregation": {
            "type": "NONE",
            "limit": 5000,
        },
        "timezone": TIMEZONE_NAME,
    }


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
        "timewindow": comparison_timewindow(),
        "showTitle": True,
        "backgroundColor": "rgba(0, 0, 0, 0)",
        "color": "rgba(0, 0, 0, 0.87)",
        "padding": "12px",
        "settings": {
            "startYear": START_YEAR,
            "endYear": END_YEAR,
            "atmosYears": [2026],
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


def widget_type_payload() -> dict[str, Any]:
    """Return the idempotent tenant widget-type definition.

    Returns:
        A ThingsBoard widget-type payload containing the direct renderer assets
        and serialized default configuration.
    """
    return {
        "fqn": WIDGET_FQN,
        "name": WIDGET_NAME,
        "deprecated": False,
        "description": (
            "Overlays January 1 through September 30 cumulative KSTS GDD for every "
            "available year and corrected ATMOS GDD where vineyard data exists."
        ),
        "descriptor": {
            "type": "timeseries",
            "sizeX": 24,
            "sizeY": 13,
            "resources": [],
            "templateHtml": _TEMPLATE_HTML,
            "templateCss": _TEMPLATE_CSS,
            "controllerScript": _CONTROLLER_SCRIPT,
            "settingsSchema": "{}",
            "dataKeySettingsSchema": "{}",
            "defaultConfig": json.dumps(default_widget_config(), separators=(",", ":")),
        },
        "scada": False,
        "tags": ["gdd", "comparison", "timeseries", "year"],
    }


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
    "END_YEAR",
    "START_YEAR",
    "WIDGET_FQN",
    "WIDGET_NAME",
    "WIDGET_TYPE_FULL_FQN",
    "comparison_timewindow",
    "dashboard_widget",
    "default_widget_config",
    "widget_type_payload",
]
