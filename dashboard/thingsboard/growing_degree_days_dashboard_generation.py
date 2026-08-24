"""Generate the ATMOS 41 vineyard growing-degree-day dashboard."""

from __future__ import annotations

from typing import Any

from dashboard.thingsboard.gdd_dashboard_layout import (
    build_gdd_dashboard_layout as _build_gdd_dashboard_layout,
)
from dashboard.thingsboard.gdd_dashboard_timewindow import (
    configure_gdd_timewindow as _configure_gdd_timewindow,
)
from dashboard.thingsboard.gdd_dashboard_widgets import (
    build_gdd_dashboard_widgets as _build_gdd_dashboard_widgets,
)
from dashboard.thingsboard.thingsboard_dashboard_templates import (
    chart_widget_template_parts as _chart_widget_template_parts,
)
from dashboard.thingsboard.thingsboard_generated_dashboard_export import (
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


def main() -> None:
    """Write a generated GDD export from the requested dashboard JSON template.

    The command reads ``--source`` as a ThingsBoard dashboard export and writes a
    deterministic JSON payload to ``--output``. Invalid or non-object JSON is reported as an
    exception and produces a nonzero process exit.
    """
    _run_generated_dashboard_cli(
        build_growing_degree_days_dashboard,
        description=__doc__,
    )


if __name__ == "__main__":
    main()
