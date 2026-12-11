#!/usr/bin/env python3
"""Generate a ThingsBoard device health dashboard export from live template data."""

from __future__ import annotations

from functools import partial

from sensors.dashboard.thingsboard.thingsboard_device_health_generation import (
    generate_dashboard as generate_device_health_dashboard,
)
from sensors.dashboard.thingsboard.thingsboard_generated_dashboard_export import (
    GeneratedDashboardJsonInput as _GeneratedDashboardJsonInput,
    run_generated_dashboard_main as _run_generated_dashboard_main,
)


main = partial(
    _run_generated_dashboard_main,
    builder=generate_device_health_dashboard,
    description=__doc__,
    json_inputs=(
        _GeneratedDashboardJsonInput("template"),
        _GeneratedDashboardJsonInput("telemetry_inventory"),
    ),
    create_output_parents=True,
)


if __name__ == "__main__":
    raise SystemExit(main())
