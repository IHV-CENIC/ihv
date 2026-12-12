"""Generate the ATMOS 41 vineyard growing-degree-day dashboard."""

from __future__ import annotations

from functools import partial
from typing import Any

from sensors.dashboard.thingsboard.gdd.dashboard_layout import (
    build_gdd_dashboard_layout as _build_gdd_dashboard_layout,
)
from sensors.dashboard.thingsboard.gdd.dashboard_timewindow import (
    configure_gdd_timewindow as _configure_gdd_timewindow,
)
from sensors.dashboard.thingsboard.gdd.dashboard_widgets import (
    build_gdd_dashboard_widgets as _build_gdd_dashboard_widgets,
)
from sensors.dashboard.thingsboard.thingsboard_dashboard_templates import (
    chart_widget_template_parts as _chart_widget_template_parts,
)
from sensors.dashboard.thingsboard.thingsboard_generated_dashboard_export import (
    prepare_generated_dashboard_export as _prepare_generated_dashboard_export,
    replace_generated_dashboard_widgets as _replace_generated_dashboard_widgets,
    run_generated_dashboard_cli as _run_generated_dashboard_cli,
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
    prepared = _prepare_generated_dashboard_export(
        source,
        title=DASHBOARD_TITLE,
        description=DASHBOARD_DESCRIPTION,
        error_prefix="GDD dashboard",
        show_entities_select=False,
    )
    template = _chart_widget_template_parts(prepared.configuration)
    _configure_gdd_timewindow(prepared.configuration)
    settings = prepared.configuration.get("settings")
    if isinstance(settings, dict):
        settings["showDashboardTimewindow"] = False

    _replace_generated_dashboard_widgets(
        prepared.configuration,
        prepared.layout_sections,
        widgets=_build_gdd_dashboard_widgets(template),
        layout_widgets=_build_gdd_dashboard_layout(template.layout),
    )
    return prepared.dashboard


main = partial(
    _run_generated_dashboard_cli,
    build_growing_degree_days_dashboard,
    description=__doc__,
)


if __name__ == "__main__":
    main()
