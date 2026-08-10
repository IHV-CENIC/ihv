"""Generate the deterministic vineyard block growing-degree-day dashboard.

The command composes source resolution, shared season-timewindow policy, block
chart/layout construction, and generated-export replacement. Each lower-level
payload surface remains owned by its dedicated module.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from dashboard.thingsboard.block_gdd_dashboard_widgets import (
    build_block_gdd_dashboard_content,
)
from dashboard.thingsboard.block_gdd_sources import resolve_block_gdd_sources
from dashboard.thingsboard.gdd_dashboard_timewindow import configure_gdd_timewindow
from dashboard.thingsboard.thingsboard_generated_dashboard_helpers import (
    chart_widget_template_parts,
    prepare_generated_dashboard_export,
    replace_generated_dashboard_widgets,
)
from scripts.json_helpers import load_json_object, write_json


DASHBOARD_TITLE = "Block Growing Degree Days"
DASHBOARD_DESCRIPTION = (
    "January 1 through September 30 cumulative base-50 °F growing degree days. The overview "
    "averages each block's upslope and downslope EM500 daily air temperatures and compares "
    "them with corrected ATMOS 41 and independent KSTS. A second overview compares corrected "
    "block-soil GDD with those air references. Each block card compares corrected "
    "upslope air, upslope soil, downslope air, downslope soil, and Weather Station GDD. "
    "Multi-probe soil devices are equal-weighted before calculation. Missing source "
    "air components use KSTS for that day; missing soil components use KSTS plus a uniform "
    "+4 °C summer offset. Every derived telemetry field and label identifies the series as "
    "corrected. Air-derived curves are dashed, soil curves are solid, and the bottom guide "
    "card describes every line family's source and correction."
)
SERVER_ASSIGNED_FIELDS = {
    "assignedCustomers",
    "createdTime",
    "customerId",
    "externalId",
    "id",
    "publicCustomerId",
    "tenantId",
    "version",
}


def build_block_gdd_dashboard(
    source: dict[str, Any],
    telemetry_inventory: dict[str, Any],
    mapping: dict[str, Any],
) -> dict[str, Any]:
    """Build a deterministic seven-card dashboard from tracked live schemas.

    Args:
        source: Export whose chart and layout fragments provide the template.
        telemetry_inventory: Tracked ThingsBoard device and telemetry-key inventory.
        mapping: Canonical device-to-block and slope mapping.

    Returns:
        A detached dashboard export with generated block-GDD widgets and layouts.

    Raises:
        ValueError: If required source devices, telemetry keys, or template parts are missing.
    """

    sources = resolve_block_gdd_sources(telemetry_inventory, mapping)
    prepared = prepare_generated_dashboard_export(
        source,
        title=DASHBOARD_TITLE,
        description=DASHBOARD_DESCRIPTION,
        error_prefix="Block GDD dashboard",
        show_entities_select=False,
    )
    template = chart_widget_template_parts(prepared.configuration)
    configure_gdd_timewindow(prepared.configuration)
    settings = prepared.configuration.get("settings")
    if isinstance(settings, dict):
        settings["showDashboardTimewindow"] = False
    content = build_block_gdd_dashboard_content(template, sources)
    replace_generated_dashboard_widgets(
        prepared.configuration,
        prepared.layout_sections,
        widgets=content.widgets,
        layout_widgets=content.layouts,
    )
    for field in SERVER_ASSIGNED_FIELDS:
        prepared.dashboard.pop(field, None)
    return prepared.dashboard


def main() -> int:
    """Generate and write the tracked block-GDD dashboard export.

    Returns:
        Zero after the generated JSON is written successfully.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument(
        "--telemetry-inventory",
        type=Path,
        default=Path("dashboard/thingsboard/thingsboard_telemetry_keys.json"),
    )
    parser.add_argument(
        "--mapping",
        type=Path,
        default=Path("dashboard/device_block_map.json"),
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source = load_json_object(args.source)
    dashboard = build_block_gdd_dashboard(
        source,
        load_json_object(args.telemetry_inventory),
        load_json_object(args.mapping),
    )
    write_json(args.output, dashboard, create_parents=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
