"""Build cached planning inputs for the GIS field capture schedule.

This command coordinates checked-in sensor/KML source parsing and optional i360 calibration
artifacts, delegates schedule policy to :mod:`GIS.field_capture.drone_schedule_planning`, and
writes the consolidated JSON payload consumed by the field planning notes.

Examples:
    python -m GIS.field_capture.analyze_drone_schedule_inputs
"""

from __future__ import annotations

import json
from pathlib import Path

from GIS.field_capture.drone_schedule_inputs_sources import (
    parse_blocks,
    parse_sensor_blocks,
)
from GIS.field_capture.drone_schedule_planning import (
    build_drone_calibration,
    build_schedule_plan,
)
from GIS.field_capture.i360_calibration import build_i360_calibration

OUTPUT_JSON = Path(__file__).resolve().parent / "drone_schedule_inputs.json"


def build_schedule_inputs() -> dict[str, object]:
    """Load checked-in sources and assemble the field-capture planning payload.

    Returns:
        Drone and i360 calibrations plus the pure schedule plan for current GIS inputs.
    """
    sensor_blocks = parse_sensor_blocks()
    blocks = parse_blocks()
    calibration = build_drone_calibration(blocks)
    minutes_per_acre = float(calibration.get("minutes_per_acre") or 0.0)
    i360_calibration = build_i360_calibration(
        blocks,
        drone_minutes_per_acre=minutes_per_acre,
    )
    return build_schedule_plan(
        blocks=blocks,
        sensor_blocks=sensor_blocks,
        calibration=calibration,
        i360_calibration=i360_calibration,
    )


def main() -> None:
    """Write the refreshed planning payload and print the checked-in cache path."""
    payload = build_schedule_inputs()
    OUTPUT_JSON.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(OUTPUT_JSON)


if __name__ == "__main__":
    main()
