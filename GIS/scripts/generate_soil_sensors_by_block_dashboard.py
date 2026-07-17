#!/usr/bin/env python3
"""Generate a ThingsBoard soil-sensor dashboard grouped by vineyard block."""

from __future__ import annotations

import argparse
import copy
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
from dashboard.thingsboard.thingsboard_dashboard_helpers import (  # noqa: E402
    main_layout_from_dashboard,
)
from dashboard.thingsboard.thingsboard_generated_dashboard_helpers import (  # noqa: E402
    prepare_generated_dashboard_export,
    replace_generated_dashboard_widgets,
)
from dashboard.thingsboard.thingsboard_soil_block_dashboard_generation import (  # noqa: E402
    widget_id_for_block,
)
from dashboard.thingsboard.thingsboard_soil_block_entry_discovery import (  # noqa: E402
    is_supported_soil_entry,
    ordered_widget_groups,
    widget_entries,
)
from dashboard.thingsboard.thingsboard_soil_block_quad_entries import quad_entries  # noqa: E402
from dashboard.thingsboard.thingsboard_soil_block_dashboard_layout import (  # noqa: E402
    configured_widget,
    existing_widget_id_for_group,
    existing_widget_maps,
    layout_payload,
    preferred_widget_size,
)
from dashboard.thingsboard.thingsboard_soil_dashboard_helpers import (  # noqa: E402
    widget_group_for_block,
)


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
    """Generate a new dashboard export with widgets grouped by block."""
    prepared_dashboard = prepare_generated_dashboard_export(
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

    existing_main_layout = main_layout_from_dashboard(existing_dashboard)
    if isinstance(existing_main_layout, dict):
        for key, value in existing_main_layout.items():
            if key != "widgets":
                main_layout[key] = copy.deepcopy(value)

    template_entries = widget_entries(template, telemetry_inventory, mapping)
    entries = [entry for entry in template_entries if is_supported_soil_entry(entry)]
    entries.extend(
        quad_entries(
            template_entries=entries,
            telemetry_inventory=telemetry_inventory,
            mapping=mapping,
        )
    )

    preferred_size = preferred_widget_size(existing_dashboard)
    existing_widgets, existing_layout_widgets, title_to_widget_id = existing_widget_maps(
        existing_dashboard
    )

    widget_map: dict[str, Any] = {}
    layout_map: dict[str, Any] = {}
    next_row = 0
    if existing_layout_widgets:
        next_row = max(
            (
                cell.get("row", 0) + cell.get("sizeY", preferred_size[1])
                for cell in existing_layout_widgets.values()
                if isinstance(cell, dict)
            ),
            default=0,
        )
    for group_name in ordered_widget_groups(mapping, entries):
        group_entries = [
            entry for entry in entries if widget_group_for_block(entry.block) == group_name
        ]
        if not group_entries:
            continue
        existing_widget_id = existing_widget_id_for_group(
            group_name,
            existing_widget_ids=set(existing_widgets) | set(existing_layout_widgets),
            title_to_widget_id=title_to_widget_id,
        )
        widget_id = widget_id_for_block(group_name)
        existing_widget = None
        existing_cell = None
        if isinstance(existing_widget_id, str):
            existing_widget = existing_widgets.get(existing_widget_id)
            existing_cell = existing_layout_widgets.get(existing_widget_id)
        widget = configured_widget(
            group_name,
            group_entries,
            widget_id=widget_id,
            existing_widget=existing_widget,
            default_size=preferred_size,
        )
        widget_map[widget_id] = widget

        row = next_row
        col = 0
        if isinstance(existing_cell, dict):
            existing_row = existing_cell.get("row")
            existing_col = existing_cell.get("col")
            if isinstance(existing_row, int):
                row = existing_row
            if isinstance(existing_col, int):
                col = existing_col
        layout_map[widget_id] = layout_payload(
            row=row,
            col=col,
            size_x=widget["sizeX"],
            size_y=widget["sizeY"],
            existing_cell=existing_cell if isinstance(existing_cell, dict) else None,
        )
        if not isinstance(existing_cell, dict):
            next_row += widget["sizeY"]

    replace_generated_dashboard_widgets(
        configuration,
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
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--existing-dashboard",
        type=Path,
        help="Optional existing dashboard export used to preserve widget sizing and layout.",
    )
    args = parser.parse_args()

    sources = load_dashboard_generation_sources(
        template_path=args.template,
        telemetry_inventory_path=args.telemetry_inventory,
        mapping_path=args.mapping,
    )
    existing_dashboard = load_optional_dashboard(
        args.existing_dashboard,
        fallback_path=args.output,
    )
    generated = generate_dashboard(
        sources.template,
        sources.telemetry_inventory,
        sources.mapping,
        existing_dashboard=existing_dashboard,
    )
    write_dashboard_export(args.output, generated)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
