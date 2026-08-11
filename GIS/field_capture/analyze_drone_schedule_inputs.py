"""Build cached planning inputs for the GIS field capture schedule.

This command coordinates sensor/PostGIS source loading and optional i360 calibration
artifacts, composes the direct block and cadence policy owners, and writes the consolidated
JSON payload consumed by the field planning notes.

Examples:
    python -m GIS.field_capture.analyze_drone_schedule_inputs
"""

from __future__ import annotations

import json
from pathlib import Path

from GIS.field_capture.drone_schedule_blocks import (
    build_drone_calibration,
    build_ranked_blocks,
)
from GIS.field_capture.drone_schedule_cadence import (
    build_cadence_scenarios,
    build_tier_summaries,
)
from GIS.field_capture.drone_schedule_inputs_sources import parse_blocks, parse_sensor_blocks
from GIS.field_capture.i360_calibration import build_i360_calibration

OUTPUT_JSON = Path(__file__).resolve().parent / "drone_schedule_inputs.json"


def build_schedule_inputs() -> dict[str, object]:
    """Load canonical sources and assemble the field-capture planning payload.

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
    ranked_blocks, style_counts = build_ranked_blocks(
        blocks,
        sensor_blocks,
        drone_minutes_per_acre=minutes_per_acre,
        i360_minutes_per_acre=float(i360_calibration.get("minutes_per_acre") or 0.0),
        observed_i360_minutes_by_block={
            str(block_name): float(minutes)
            for block_name, minutes in (
                i360_calibration.get("observed_minutes_by_block") or {}
            ).items()
        },
    )
    tier_summaries = build_tier_summaries(ranked_blocks)
    return {
        "calibration": calibration,
        "i360_calibration": i360_calibration,
        "sensor_blocks": sensor_blocks,
        "style_counts": style_counts,
        "tier_summaries": tier_summaries,
        "cadence_scenarios": build_cadence_scenarios(tier_summaries),
        "ranked_blocks": ranked_blocks,
    }


def main() -> None:
    """Write the refreshed planning payload and print the checked-in cache path."""
    payload = build_schedule_inputs()
    OUTPUT_JSON.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(OUTPUT_JSON)


if __name__ == "__main__":
    main()
