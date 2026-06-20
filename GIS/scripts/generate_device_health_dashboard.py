#!/usr/bin/env python3
"""Generate a ThingsBoard device health dashboard export from live template data."""

from __future__ import annotations

import argparse
from pathlib import Path

try:
    from GIS.scripts.direct_script_bootstrap import bootstrap_repo_root
except ModuleNotFoundError:  # Direct execution from GIS/scripts.
    from direct_script_bootstrap import bootstrap_repo_root

bootstrap_repo_root()

from dashboard.thingsboard.thingsboard_dashboard_generation_io import (  # noqa: E402
    load_dashboard_template_sources,
    write_dashboard_export,
)
from dashboard.thingsboard.thingsboard_device_health_generation import (  # noqa: E402
    generate_dashboard as generate_device_health_dashboard,
)


def main() -> int:
    """Parse CLI arguments and write the generated device-health dashboard JSON."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--template", type=Path, required=True)
    parser.add_argument("--telemetry-inventory", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    sources = load_dashboard_template_sources(
        template_path=args.template,
        telemetry_inventory_path=args.telemetry_inventory,
    )
    generated = generate_device_health_dashboard(sources.template, sources.telemetry_inventory)
    write_dashboard_export(args.output, generated)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
