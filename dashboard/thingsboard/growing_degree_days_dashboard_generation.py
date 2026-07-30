"""Generate the ATMOS 41 vineyard growing-degree-day dashboard."""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from dashboard.thingsboard.gdd_dashboard_widgets import (
    DAY_MS as _DAY_MS,
    SEASON_END_MONTH as _SEASON_END_MONTH,
    SEASON_START_MONTH as _SEASON_START_MONTH,
    SEASON_YEAR as _SEASON_YEAR,
    TIMEZONE as _TIMEZONE,
    build_gdd_dashboard_content as _build_gdd_dashboard_content,
)
from dashboard.thingsboard.thingsboard_dashboard_templates import required_mapping
from dashboard.thingsboard.thingsboard_generated_dashboard_helpers import (
    chart_widget_template_parts,
    prepare_generated_dashboard_export,
    replace_generated_dashboard_widgets,
)


DASHBOARD_TITLE = "Growing Degree Days"
DASHBOARD_DESCRIPTION = (
    "Vineyard growing degree days for the selected January 1 through September 30 season. "
    "KSTS is available from 2020; corrected ATMOS appears only in years with vineyard sensor "
    "data. A separate multi-year card overlays every KSTS season and corrected ATMOS where "
    "available. Cumulative lines begin January 1. Corrected ATMOS uses the vineyard sensor "
    "whenever a daily mean exists and KSTS only for a missing day; source telemetry makes "
    "each substitution auditable. GDD uses mean air temperature, a 50 °F (10 °C) base, and "
    "no upper cap."
)
SERVER_ASSIGNED_TEMPLATE_FIELDS = {
    "assignedCustomers",
    "createdTime",
    "externalId",
    "id",
    "publicCustomerId",
    "tenantId",
    "version",
}


def _configure_timewindow(configuration: dict[str, Any]) -> None:
    """Lock the dashboard to daily January-through-September aggregation.

    Args:
        configuration: Mutable ThingsBoard dashboard configuration.

    Returns:
        ``None``. The dashboard timewindow is updated in place.

    Raises:
        ValueError: If the dashboard has no object-shaped timewindow payload.
    """
    timewindow = required_mapping(
        configuration,
        "timewindow",
        "GDD dashboard template has no timewindow",
    )
    timezone = ZoneInfo(_TIMEZONE)
    visible_start = datetime(_SEASON_YEAR, _SEASON_START_MONTH, 1, tzinfo=timezone)
    visible_end = datetime(_SEASON_YEAR, _SEASON_END_MONTH + 1, 1, tzinfo=timezone)
    timewindow.update(
        {
            "hideAggregation": True,
            "hideAggInterval": True,
            "hideTimezone": False,
            "selectedTab": 1,
            "realtime": {
                "realtimeType": 0,
                "interval": _DAY_MS,
                "timewindowMs": _DAY_MS,
                "quickInterval": "CURRENT_DAY",
                "disableCustomInterval": True,
                "disableCustomGroupInterval": True,
                "hideInterval": True,
                "hideLastInterval": True,
                "hideQuickInterval": False,
            },
            "history": {
                "historyType": 1,
                "interval": _DAY_MS,
                "timewindowMs": _DAY_MS,
                "fixedTimewindow": {
                    "startTimeMs": int(visible_start.timestamp() * 1000),
                    "endTimeMs": int(visible_end.timestamp() * 1000) - 1,
                },
                "quickInterval": "CURRENT_DAY",
                "disableCustomInterval": True,
                "disableCustomGroupInterval": True,
                "hideInterval": True,
                "hideLastInterval": True,
                "hideFixedInterval": True,
                "hideQuickInterval": False,
            },
            "aggregation": {
                "type": "AVG",
                "interval": _DAY_MS,
                "limit": 400,
            },
            "timezone": _TIMEZONE,
        }
    )


def build_growing_degree_days_dashboard(source: dict[str, Any]) -> dict[str, Any]:
    """Build the tracked GDD dashboard from a live chart schema.

    Args:
        source: ThingsBoard dashboard export containing a chart widget template.

    Returns:
        A detached generated dashboard payload with stable widgets and layout.

    Raises:
        ValueError: If required dashboard, layout, chart, datasource, data-key, or
            timewindow sections are missing.
    """
    prepared = prepare_generated_dashboard_export(
        source,
        title=DASHBOARD_TITLE,
        description=DASHBOARD_DESCRIPTION,
        error_prefix="GDD dashboard",
        show_entities_select=False,
    )
    template = chart_widget_template_parts(prepared.configuration)
    _configure_timewindow(prepared.configuration)
    settings = prepared.configuration.get("settings")
    if isinstance(settings, dict):
        settings["showDashboardTimewindow"] = False

    content = _build_gdd_dashboard_content(template)
    replace_generated_dashboard_widgets(
        prepared.configuration,
        prepared.layout_sections,
        widgets=content.widgets,
        layout_widgets=content.layouts,
    )
    for field in SERVER_ASSIGNED_TEMPLATE_FIELDS:
        prepared.dashboard.pop(field, None)
    return prepared.dashboard


def main() -> None:
    """Write a generated GDD export from the requested dashboard JSON template.

    The command reads ``--source`` as a ThingsBoard dashboard export and writes a
    deterministic JSON payload to ``--output``. Invalid or non-object JSON is reported as an
    exception and produces a nonzero process exit.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source = json.loads(args.source.read_text(encoding="utf-8"))
    if not isinstance(source, dict):
        raise ValueError("Dashboard source JSON must be an object")
    args.output.write_text(
        json.dumps(build_growing_degree_days_dashboard(source), indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
