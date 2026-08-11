#!/usr/bin/env python3
"""Generate a ThingsBoard soil-sensor dashboard grouped by vineyard block."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from dashboard.thingsboard.thingsboard_generated_dashboard_export import (
    prepare_generated_dashboard_export as _prepare_generated_dashboard_export,
    replace_generated_dashboard_widgets as _replace_generated_dashboard_widgets,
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
from scripts.json_helpers import load_json_object, load_json_object_if_exists, write_json


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TEMPLATE = REPO_ROOT / "dashboard" / "thingsboard" / "soil_sensors_live.json"
DEFAULT_TELEMETRY = REPO_ROOT / "dashboard" / "thingsboard" / "thingsboard_telemetry_keys.json"
DEFAULT_MAPPING = REPO_ROOT / "dashboard" / "device_block_map.json"
DEFAULT_OUTPUT = REPO_ROOT / "dashboard" / "thingsboard" / "soil_sensors_by_block.json"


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

    _preserve_existing_layout_settings(main_layout, existing_dashboard)

    template_entries = widget_entries(template, telemetry_inventory, mapping)
    entries = [entry for entry in template_entries if is_supported_soil_entry(entry)]
    entries.extend(
        quad_entries(
            template_entries=entries,
            telemetry_inventory=telemetry_inventory,
            mapping=mapping,
        )
    )

    generated_maps = _generated_widget_maps(mapping, entries, existing_dashboard)

    _replace_generated_dashboard_widgets(
        configuration,
        layout_sections,
        widgets=generated_maps.widgets,
        layout_widgets=generated_maps.layout_widgets,
    )
    return generated


def main() -> int:
    """Parse CLI arguments, generate the dashboard, and write the export file."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--template", type=Path, default=DEFAULT_TEMPLATE)
    parser.add_argument("--telemetry-inventory", type=Path, default=DEFAULT_TELEMETRY)
    parser.add_argument("--mapping", type=Path, default=DEFAULT_MAPPING)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--existing-dashboard",
        type=Path,
        help="Optional existing dashboard export used to preserve widget sizing and layout.",
    )
    args = parser.parse_args()

    template = load_json_object(args.template)
    telemetry_inventory = load_json_object(args.telemetry_inventory)
    mapping = load_json_object(args.mapping)
    existing_dashboard = (
        load_json_object(args.existing_dashboard)
        if args.existing_dashboard is not None
        else load_json_object_if_exists(args.output)
    )
    generated = generate_dashboard(
        template,
        telemetry_inventory,
        mapping,
        existing_dashboard=existing_dashboard,
    )
    write_json(args.output, generated, create_parents=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
