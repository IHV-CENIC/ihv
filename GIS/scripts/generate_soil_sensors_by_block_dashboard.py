#!/usr/bin/env python3
"""Generate a ThingsBoard soil-sensor dashboard grouped by vineyard block."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from dashboard.thingsboard.thingsboard_dashboard_helpers import dashboard_layout_source
from dashboard.thingsboard.thingsboard_generated_dashboard_export import (
    GeneratedDashboardCliExtension as _GeneratedDashboardCliExtension,
    GeneratedDashboardCliInvocation as _GeneratedDashboardCliInvocation,
    GeneratedDashboardJsonInput as _GeneratedDashboardJsonInput,
    replace_generated_dashboard_widgets as _replace_generated_dashboard_widgets,
    prepare_generated_dashboard_export as _prepare_generated_dashboard_export,
    run_generated_dashboard_cli as _run_generated_dashboard_cli,
)
from dashboard.thingsboard.thingsboard_soil_block_dashboard_existing import (
    preserve_existing_layout_settings as _preserve_existing_layout_settings,
)
from dashboard.thingsboard.thingsboard_soil_block_dashboard_layout import (
    generated_widget_maps as _generated_widget_maps,
)
from dashboard.thingsboard.thingsboard_soil_block_entry_discovery import (
    is_supported_soil_entry,
    widget_entries,
)
from dashboard.thingsboard.thingsboard_soil_block_quad_entries import quad_entries
from scripts.json_helpers import load_json_object, load_json_object_if_exists


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TEMPLATE = REPO_ROOT / "dashboard" / "thingsboard" / "soil_sensors_live.json"
DEFAULT_TELEMETRY = REPO_ROOT / "dashboard" / "thingsboard" / "thingsboard_telemetry_keys.json"
DEFAULT_MAPPING = REPO_ROOT / "dashboard" / "device_block_map.json"
DEFAULT_OUTPUT = REPO_ROOT / "dashboard" / "thingsboard" / "soil_sensors_by_block.json"
SOIL_BLOCK_WIDGET_SIZE = (24, 5)


def generate_dashboard(
    template: dict[str, Any],
    telemetry_inventory: dict[str, Any],
    mapping: dict[str, Any],
    *,
    existing_dashboard: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate a soil-sensor dashboard with widgets grouped by block.

    Args:
        template: Source ThingsBoard soil dashboard export.
        telemetry_inventory: Live device IDs and available telemetry keys.
        mapping: Canonical device-to-block and block-order mapping.
        existing_dashboard: Optional prior export whose layout and widget sizing
            should be retained.

    Returns:
        Generated ``Soil Sensors by Block`` dashboard export.

    Raises:
        ValueError: If required template, telemetry, mapping, or layout payloads
            are missing or malformed.
    """
    prepared_dashboard = _prepare_generated_dashboard_export(
        template,
        title="Soil Sensors by Block",
        description=(
            "One soil-sensor line chart per vineyard block using "
            "dashboard/device_block_map.json, including standard and quad soil sensors only."
        ),
        error_prefix="Generated dashboard",
    )
    generated = prepared_dashboard.dashboard
    configuration = prepared_dashboard.configuration
    layout_sections = prepared_dashboard.layout_sections
    main_layout = layout_sections.main_layout
    layout_source = dashboard_layout_source(
        existing_dashboard,
        default_size=SOIL_BLOCK_WIDGET_SIZE,
    )

    _preserve_existing_layout_settings(main_layout, layout_source)

    template_entries = widget_entries(template, telemetry_inventory, mapping)
    entries = [entry for entry in template_entries if is_supported_soil_entry(entry)]
    entries.extend(
        quad_entries(
            template_entries=entries,
            telemetry_inventory=telemetry_inventory,
            mapping=mapping,
        )
    )

    generated_maps = _generated_widget_maps(mapping, entries, layout_source)

    _replace_generated_dashboard_widgets(
        configuration,
        layout_sections,
        widgets=generated_maps.widgets,
        layout_widgets=generated_maps.layout_widgets,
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
            configure_parser=_configure_soil_dashboard_parser,
            resolve_invocation=_resolve_soil_dashboard_invocation,
        ),
        create_output_parents=True,
        argv=argv,
    )
    return 0


def _configure_soil_dashboard_parser(parser: argparse.ArgumentParser) -> None:
    """Register soil-dashboard output and existing-layout options.

    Args:
        parser: Shared generated-dashboard parser to extend.

    Returns:
        ``None``. The command-specific options are registered in place.
    """

    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--existing-dashboard",
        type=Path,
        help="Optional existing dashboard export used to preserve widget sizing and layout.",
    )


def _resolve_soil_dashboard_invocation(
    args: argparse.Namespace,
) -> _GeneratedDashboardCliInvocation:
    """Resolve the soil-dashboard output and optional saved layout.

    Args:
        args: Parsed generated-dashboard command options.

    Returns:
        Output path and existing-dashboard builder arguments for the shared lifecycle.

    Raises:
        OSError: If the selected existing dashboard cannot be read.
        ValueError: If the selected existing dashboard is not object-shaped JSON.
    """

    existing_dashboard = (
        load_json_object(args.existing_dashboard)
        if args.existing_dashboard is not None
        else load_json_object_if_exists(args.output)
    )
    return _GeneratedDashboardCliInvocation(
        output_path=args.output,
        builder_kwargs={"existing_dashboard": existing_dashboard},
    )


if __name__ == "__main__":
    raise SystemExit(main())
