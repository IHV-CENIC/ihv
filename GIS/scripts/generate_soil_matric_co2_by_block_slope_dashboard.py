#!/usr/bin/env python3
"""Generate metric-specific ThingsBoard sensor dashboards grouped by vineyard block."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    from GIS.scripts.direct_script_bootstrap import bootstrap_repo_root
except ModuleNotFoundError:  # Direct execution from GIS/scripts.
    from direct_script_bootstrap import bootstrap_repo_root

bootstrap_repo_root()

from dashboard.thingsboard.thingsboard_dashboard_generation_io import (  # noqa: E402
    load_dashboard_generation_sources,
    load_optional_dashboard,
    write_dashboard_export,
)
from dashboard.thingsboard.thingsboard_generated_dashboard_helpers import (  # noqa: E402
    chart_widget_template_parts,
    prepare_generated_dashboard_export,
    replace_generated_dashboard_widgets,
)
from dashboard.thingsboard.thingsboard_grouped_layout_order import (  # noqa: E402
    ordered_group_keys,
)
from dashboard.thingsboard.thingsboard_grouped_layout_placement import (  # noqa: E402
    default_layout_positions,
    exact_layout_positions,
)
from dashboard.thingsboard.thingsboard_grouped_layout_source import (  # noqa: E402
    preferred_widget_size,
    title_to_layout_cells,
)
from dashboard.thingsboard.thingsboard_datasource_helpers import clone_layout_cell  # noqa: E402
from dashboard.thingsboard.thingsboard_metric_dashboard_generation import (  # noqa: E402
    MetricWidgetRenderRequest,
    configure_widget,
    widget_id_for_group,
)
from dashboard.thingsboard.thingsboard_metric_entries import (  # noqa: E402
    device_entries,
    group_key_parts,
    grouped_entries,
)


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TEMPLATE = REPO_ROOT / "dashboard" / "thingsboard" / "soil_sensors_live.json"
DEFAULT_TELEMETRY = REPO_ROOT / "dashboard" / "thingsboard" / "thingsboard_telemetry_keys.json"
DEFAULT_MAPPING = REPO_ROOT / "dashboard" / "device_block_map.json"
DEFAULT_BLOCK_LAYOUT_DASHBOARD = (
    REPO_ROOT / "dashboard" / "thingsboard" / "soil_sensors_by_block.json"
)


@dataclass(frozen=True)
class MetricSpec:
    """Configuration for one generated dashboard variant."""

    metric: str
    title: str
    description: str
    group_by_slope: bool
    output_path: Path
    layout_template_path: Path


METRIC_SPECS = {
    "soil": MetricSpec(
        metric="soil",
        title="Soil Sensors by Block/Slope",
        description="One soil sensor widget per vineyard block group and slope.",
        group_by_slope=True,
        output_path=(
            REPO_ROOT / "dashboard" / "thingsboard" / "soil_sensors_by_block_slope.json"
        ),
        layout_template_path=DEFAULT_BLOCK_LAYOUT_DASHBOARD,
    ),
    "matric": MetricSpec(
        metric="matric",
        title="Matric Sensors by Block",
        description="One matric sensor widget per vineyard block group.",
        group_by_slope=False,
        output_path=(REPO_ROOT / "dashboard" / "thingsboard" / "matric_sensors_by_block.json"),
        layout_template_path=DEFAULT_BLOCK_LAYOUT_DASHBOARD,
    ),
    "co2": MetricSpec(
        metric="co2",
        title="CO2 by Block",
        description="One CO2 widget per vineyard block group.",
        group_by_slope=False,
        output_path=REPO_ROOT / "dashboard" / "thingsboard" / "co2_by_block.json",
        layout_template_path=DEFAULT_BLOCK_LAYOUT_DASHBOARD,
    ),
}


def metric_spec(metric: str) -> MetricSpec:
    """Return the dashboard configuration for one metric."""
    try:
        return METRIC_SPECS[metric]
    except KeyError as exc:
        raise ValueError(f"Unsupported metric {metric}") from exc


def default_layout_dashboard(metric: str) -> Path:
    """Return the preferred layout source for one metric's generated dashboard."""
    spec = metric_spec(metric)
    if spec.output_path.exists():
        return spec.output_path
    return spec.layout_template_path


def generate_dashboard(
    template: dict[str, Any],
    telemetry_inventory: dict[str, Any],
    mapping: dict[str, Any],
    *,
    layout_dashboard: dict[str, Any] | None = None,
    metric_filter: str,
) -> dict[str, Any]:
    """Generate a grouped dashboard export for a single metric type."""
    spec = metric_spec(metric_filter)
    configuration = template.get("configuration")
    if not isinstance(configuration, dict):
        raise ValueError("Template dashboard configuration is missing")
    template_parts = chart_widget_template_parts(configuration)

    all_entries = device_entries(telemetry_inventory, mapping)
    entries = [entry for entry in all_entries if entry.metric == spec.metric]

    grouped = grouped_entries(entries, group_by_slope=spec.group_by_slope)
    widget_size = preferred_widget_size(layout_dashboard)
    source_cells = title_to_layout_cells(layout_dashboard)

    prepared_dashboard = prepare_generated_dashboard_export(
        template,
        title=spec.title,
        description=spec.description,
        error_prefix="Generated dashboard",
        show_entities_select=False,
    )
    generated = prepared_dashboard.dashboard
    generated_configuration = prepared_dashboard.configuration
    layout_sections = prepared_dashboard.layout_sections

    widget_map: dict[str, Any] = {}
    layout_map: dict[str, Any] = {}
    ordered_keys = ordered_group_keys(
        mapping,
        grouped,
        layout_dashboard,
        group_by_slope=spec.group_by_slope,
    )
    positions = exact_layout_positions(
        ordered_keys,
        source_cells,
        group_by_slope=spec.group_by_slope,
    )
    if len(positions) < len(ordered_keys):
        positions.update(
            default_layout_positions(
                mapping,
                grouped,
                source_cells,
                ordered_keys,
                group_by_slope=spec.group_by_slope,
                widget_size=widget_size,
                occupied_positions=positions,
            )
        )

    for group_key in ordered_keys:
        group_name, slope = group_key_parts(
            group_key,
            group_by_slope=spec.group_by_slope,
        )
        widget_id = widget_id_for_group(group_name, slope)
        widget_map[widget_id] = configure_widget(
            MetricWidgetRenderRequest(
                template_widget=template_parts.widget,
                template_datasource=template_parts.datasource,
                template_datakey=template_parts.datakey,
                block=group_name,
                slope=slope,
                entries=grouped[group_key],
                widget_id=widget_id,
                widget_size=widget_size,
                group_by_slope=spec.group_by_slope,
            )
        )
        row, col = positions.get(group_key, (0, 0))
        layout_map[widget_id] = clone_layout_cell(
            template_parts.layout,
            widget_size=widget_size,
            row=row,
            col=col,
        )

    replace_generated_dashboard_widgets(
        generated_configuration,
        layout_sections,
        widgets=widget_map,
        layout_widgets=layout_map,
    )
    return generated


def main() -> int:
    """Parse CLI arguments, generate the dashboard, and write the export file."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--template", type=Path, default=DEFAULT_TEMPLATE)
    parser.add_argument("--telemetry-inventory", type=Path, default=DEFAULT_TELEMETRY)
    parser.add_argument("--mapping", type=Path, default=DEFAULT_MAPPING)
    parser.add_argument("--metric", type=str, choices=["soil", "matric", "co2"], required=True)
    parser.add_argument("--layout-dashboard", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    sources = load_dashboard_generation_sources(
        template_path=args.template,
        telemetry_inventory_path=args.telemetry_inventory,
        mapping_path=args.mapping,
    )
    layout_dashboard_path = args.layout_dashboard or default_layout_dashboard(args.metric)
    layout_dashboard = load_optional_dashboard(
        layout_dashboard_path,
        missing_explicit_ok=True,
    )
    generated = generate_dashboard(
        sources.template,
        sources.telemetry_inventory,
        sources.mapping,
        layout_dashboard=layout_dashboard,
        metric_filter=args.metric,
    )
    output_path = args.output or metric_spec(args.metric).output_path
    write_dashboard_export(output_path, generated)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
