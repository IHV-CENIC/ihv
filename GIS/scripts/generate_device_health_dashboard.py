#!/usr/bin/env python3
"""Generate a ThingsBoard device health dashboard export from live template data."""

from __future__ import annotations

from collections.abc import Sequence

from dashboard.thingsboard.thingsboard_device_health_generation import (
    generate_dashboard as generate_device_health_dashboard,
)
from dashboard.thingsboard.thingsboard_generated_dashboard_export import (
    GeneratedDashboardJsonInput as _GeneratedDashboardJsonInput,
    run_generated_dashboard_cli as _run_generated_dashboard_cli,
)


def main(argv: Sequence[str] | None = None) -> int:
    """Write a device-health dashboard from required template and inventory JSON.

    Args:
        argv: Optional command arguments; process arguments are used when omitted.

    Returns:
        Zero after writing the generated dashboard successfully.
    """

    _run_generated_dashboard_cli(
        generate_device_health_dashboard,
        description=__doc__,
        json_inputs=(
            _GeneratedDashboardJsonInput("template"),
            _GeneratedDashboardJsonInput("telemetry_inventory"),
        ),
        create_output_parents=True,
        argv=argv,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
