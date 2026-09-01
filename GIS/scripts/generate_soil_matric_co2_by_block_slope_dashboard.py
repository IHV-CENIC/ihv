#!/usr/bin/env python3
"""Generate metric-specific ThingsBoard sensor dashboards grouped by vineyard block."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dashboard.thingsboard.thingsboard_dashboard_helpers import dashboard_layout_source
from dashboard.thingsboard.thingsboard_dashboard_templates import (
    chart_widget_template_parts as _chart_widget_template_parts,
)
from dashboard.thingsboard.thingsboard_generated_dashboard_export import (
    GeneratedDashboardCliExtension as _GeneratedDashboardCliExtension,
    GeneratedDashboardCliInvocation as _GeneratedDashboardCliInvocation,
    GeneratedDashboardJsonInput as _GeneratedDashboardJsonInput,
    prepare_generated_dashboard_export as _prepare_generated_dashboard_export,
    replace_generated_dashboard_widgets as _replace_generated_dashboard_widgets,
    run_generated_dashboard_cli as _run_generated_dashboard_cli,
)
from dashboard.thingsboard.thingsboard_grouped_layout_defaults import (
    default_layout_positions,
)
from dashboard.thingsboard.thingsboard_grouped_layout_exact import (
    exact_layout_positions,
)
from dashboard.thingsboard.thingsboard_grouped_layout_order import (
    ordered_group_keys,
)
from dashboard.thingsboard.thingsboard_grouped_layout_source import (
    GROUPED_WIDGET_SIZE,
)
from dashboard.thingsboard.thingsboard_widget_shells import clone_layout_cell
from dashboard.thingsboard.thingsboard_metric_dashboard_generation import (
    MetricWidgetRenderRequest,
    configure_widget,
    widget_id_for_group,
)
from dashboard.thingsboard.thingsboard_metric_entries import (
    device_entries,
    group_key_parts,
    grouped_entries,
)
from scripts.json_helpers import load_json_object_if_exists


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TEMPLATE = REPO_ROOT / "dashboard" / "thingsboard" / "soil_sensors_live.json"
DEFAULT_TELEMETRY = REPO_ROOT / "dashboard" / "thingsboard" / "thingsboard_telemetry_keys.json"
DEFAULT_MAPPING = REPO_ROOT / "dashboard" / "device_block_map.json"
DEFAULT_BLOCK_LAYOUT_DASHBOARD = (
    REPO_ROOT / "dashboard" / "thingsboard" / "soil_sensors_by_block.json"
)


@dataclass(frozen=True)
class MetricSpec:
    """Configuration for one generated dashboard variant.

    Attributes:
        metric: Command-line metric selector and entry filter.
        title: Generated ThingsBoard dashboard title.
        description: Generated dashboard description.
        group_by_slope: Whether widget groups distinguish vineyard slope.
        output_path: Default generated export destination.
        layout_template_path: Fallback layout source when no prior export exists.
    """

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
    """Return the dashboard configuration for one metric.

    Args:
        metric: Metric selector from the generated-dashboard command.

    Returns:
        Immutable title, grouping, output, and fallback-layout policy.

    Raises:
        ValueError: If ``metric`` is not a supported dashboard variant.
    """

    try:
        return METRIC_SPECS[metric]
    except KeyError as exc:
        raise ValueError(f"Unsupported metric {metric}") from exc


def default_layout_dashboard(metric: str) -> Path:
    """Return the preferred layout source for one metric's generated dashboard.

    Args:
        metric: Supported dashboard metric selector.

    Returns:
        The existing metric export when present, otherwise its fallback layout template.

    Raises:
        ValueError: If ``metric`` is not a supported dashboard variant.
    """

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
    """Generate a grouped dashboard export for a single metric type.

    Args:
        template: Source ThingsBoard dashboard export containing the chart template.
        telemetry_inventory: Live device IDs and available telemetry keys.
        mapping: Canonical device-to-block and block-order mapping.
        layout_dashboard: Optional prior export whose widget dimensions and cells are reused.
        metric_filter: Metric variant to select from the telemetry inventory.

    Returns:
        Generated metric-specific ThingsBoard dashboard export.

    Raises:
        ValueError: If the metric is unsupported or required dashboard/template payloads are
            missing or malformed.
    """

    spec = metric_spec(metric_filter)
    configuration = template.get("configuration")
    if not isinstance(configuration, dict):
        raise ValueError("Template dashboard configuration is missing")
    template_parts = _chart_widget_template_parts(configuration)

    all_entries = device_entries(telemetry_inventory, mapping)
    entries = [entry for entry in all_entries if entry.metric == spec.metric]

    grouped = grouped_entries(entries, group_by_slope=spec.group_by_slope)
    layout_source = dashboard_layout_source(
        layout_dashboard,
        default_size=GROUPED_WIDGET_SIZE,
    )
    widget_size = layout_source.widget_size
    source_cells = layout_source.layout_cells_by_title

    prepared_dashboard = _prepare_generated_dashboard_export(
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
        source_cells,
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

    _replace_generated_dashboard_widgets(
        generated_configuration,
        layout_sections,
        widgets=widget_map,
        layout_widgets=layout_map,
    )
    return generated


def main(argv: Sequence[str] | None = None) -> int:
    """Parse CLI arguments, generate the dashboard, and write the export file.

    Args:
        argv: Optional command arguments; process arguments are used when omitted.

    Returns:
        Zero after writing the generated dashboard successfully.

    Raises:
        OSError: If an input cannot be read or the output cannot be written.
        ValueError: If an input is not object-shaped or dashboard generation fails.
        TypeError: If the generated dashboard is not JSON serializable.
    """

    _run_generated_dashboard_cli(
        generate_dashboard,
        description=None,
        json_inputs=(
            _GeneratedDashboardJsonInput("template", DEFAULT_TEMPLATE),
            _GeneratedDashboardJsonInput("telemetry_inventory", DEFAULT_TELEMETRY),
            _GeneratedDashboardJsonInput("mapping", DEFAULT_MAPPING),
        ),
        extension=_GeneratedDashboardCliExtension(
            configure_parser=_configure_metric_dashboard_parser,
            resolve_invocation=_resolve_metric_dashboard_invocation,
        ),
        create_output_parents=True,
        argv=argv,
    )
    return 0


def _configure_metric_dashboard_parser(parser: argparse.ArgumentParser) -> None:
    """Register metric, layout, and output options on the shared parser.

    Args:
        parser: Shared generated-dashboard parser to extend.

    Returns:
        ``None``. The command-specific options are registered in place.
    """

    parser.add_argument("--metric", type=str, choices=["soil", "matric", "co2"], required=True)
    parser.add_argument("--layout-dashboard", type=Path)
    parser.add_argument("--output", type=Path)


def _resolve_metric_dashboard_invocation(
    args: argparse.Namespace,
) -> _GeneratedDashboardCliInvocation:
    """Resolve the selected metric's output and optional saved layout.

    Args:
        args: Parsed generated-dashboard command options.

    Returns:
        Output path plus metric and layout builder arguments for the shared lifecycle.

    Raises:
        OSError: If the selected layout dashboard cannot be read.
        ValueError: If the selected layout dashboard is not object-shaped JSON.
    """

    layout_dashboard_path = args.layout_dashboard or default_layout_dashboard(args.metric)
    layout_dashboard = load_json_object_if_exists(layout_dashboard_path)
    output_path = args.output or metric_spec(args.metric).output_path
    return _GeneratedDashboardCliInvocation(
        output_path=output_path,
        builder_kwargs={
            "layout_dashboard": layout_dashboard,
            "metric_filter": args.metric,
        },
    )


if __name__ == "__main__":
    raise SystemExit(main())
