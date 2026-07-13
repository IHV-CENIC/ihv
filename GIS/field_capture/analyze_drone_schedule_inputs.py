"""Build cached planning inputs for the GIS field capture schedule.

This helper coordinates checked-in sensor/KML source parsing, optional i360 calibration
artifacts, and schedule calculations before writing the consolidated JSON payload consumed by
the field planning notes.

Example:
    python GIS/field_capture/analyze_drone_schedule_inputs.py
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from GIS.field_capture.drone_schedule_inputs_sources import (
    parse_blocks,
    parse_sensor_blocks,
)
from GIS.field_capture.i360_calibration import build_i360_calibration

OUTPUT_JSON = Path(__file__).resolve().parent / "drone_schedule_inputs.json"
NON_GRAPE_SENSOR_BLOCKS = {"I"}
REFERENCE_FLIGHT_MINUTES = {"P": 21.0, "Ca": 31.0}
TIME_BUFFER_MULTIPLIER = 1.5


def build_calibration(blocks: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Compute the drone-minutes-per-acre baseline from the reference block timings.

    Args:
        blocks: Parsed block metadata keyed by normalized block name.

    Returns:
        Calibration metadata describing the measured reference blocks, their acreage, and the
        derived drone minutes-per-acre rate plus the configured time buffer multiplier.
    """
    reference_acres_by_block = {
        block_name: float(blocks.get(block_name, {}).get("acres") or 0.0)
        for block_name in REFERENCE_FLIGHT_MINUTES
    }
    reference_total_minutes = sum(REFERENCE_FLIGHT_MINUTES.values())
    reference_total_acres = sum(reference_acres_by_block.values())
    minutes_per_acre = (
        reference_total_minutes / reference_total_acres if reference_total_acres > 0 else 0.0
    )
    return {
        "reference_blocks": dict(REFERENCE_FLIGHT_MINUTES),
        "reference_acres_by_block": reference_acres_by_block,
        "reference_total_minutes": reference_total_minutes,
        "reference_total_acres": reference_total_acres,
        "minutes_per_acre": minutes_per_acre,
        "time_buffer_multiplier": TIME_BUFFER_MULTIPLIER,
    }


def build_schedule_inputs() -> dict[str, Any]:
    """Assemble the full planning payload consumed by the field capture schedule notes.

    Returns:
        A dictionary containing drone and i360 calibrations, ranked block estimates, tier
        summaries, and cadence scenarios for the current GIS and metadata inputs.
    """
    sensor_blocks = parse_sensor_blocks()
    blocks = parse_blocks()
    calibration = build_calibration(blocks)
    minutes_per_acre = float(calibration.get("minutes_per_acre") or 0.0)
    i360_calibration = build_i360_calibration(
        blocks,
        drone_minutes_per_acre=minutes_per_acre,
    )
    i360_minutes_per_acre = float(i360_calibration.get("minutes_per_acre") or 0.0)
    observed_i360_minutes_by_block = {
        str(block_name): float(minutes)
        for block_name, minutes in (
            i360_calibration.get("observed_minutes_by_block") or {}
        ).items()
    }

    ranked_blocks: list[dict[str, Any]] = []
    style_counts: Counter[str] = Counter()
    for block_name, block_info in blocks.items():
        sensor_devices = sensor_blocks.get(block_name, [])
        style_class = str(block_info.get("style_class") or "other")
        style_counts[style_class] += 1

        if block_name in NON_GRAPE_SENSOR_BLOCKS:
            priority_tier = 3
            priority_reason = "non-bearing block despite installed sensors"
        elif sensor_devices:
            priority_tier = 1
            priority_reason = "sensor block"
        elif style_class == "green-shaded":
            priority_tier = 2
            priority_reason = "green shading in GIS"
        else:
            priority_tier = 3
            priority_reason = "red-outline or otherwise lower-priority block"

        acres = float(block_info.get("acres") or 0.0)
        est_minutes = REFERENCE_FLIGHT_MINUTES.get(block_name)
        if est_minutes is None:
            est_minutes = acres * minutes_per_acre if minutes_per_acre else 0.0
        est_i360_minutes = observed_i360_minutes_by_block.get(block_name)
        if est_i360_minutes is None:
            est_i360_minutes = acres * i360_minutes_per_acre if i360_minutes_per_acre else None
        ranked_blocks.append(
            {
                "block": block_name,
                "acres": acres,
                "sensor_count": len(sensor_devices),
                "sensor_devices": sensor_devices,
                "style_class": style_class,
                "priority_tier": priority_tier,
                "priority_reason": priority_reason,
                "estimated_flight_minutes": est_minutes,
                "estimated_flight_hours": est_minutes / 60.0 if est_minutes else 0.0,
                "buffered_flight_minutes": est_minutes * TIME_BUFFER_MULTIPLIER,
                "buffered_flight_hours": (
                    est_minutes * TIME_BUFFER_MULTIPLIER / 60.0 if est_minutes else 0.0
                ),
                "estimated_i360_minutes": est_i360_minutes,
                "estimated_i360_hours": (
                    est_i360_minutes / 60.0 if est_i360_minutes is not None else None
                ),
                "has_i360_estimate": est_i360_minutes is not None,
            }
        )

    ranked_blocks.sort(
        key=lambda item: (
            item["priority_tier"],
            -item["sensor_count"],
            -item["estimated_flight_minutes"],
            item["block"],
        )
    )

    tier_summaries: list[dict[str, Any]] = []
    cumulative_minutes = 0.0
    for tier in (1, 2, 3):
        tier_blocks = [item for item in ranked_blocks if item["priority_tier"] == tier]
        tier_minutes = sum(item["estimated_flight_minutes"] for item in tier_blocks)
        buffered_tier_minutes = sum(item["buffered_flight_minutes"] for item in tier_blocks)
        i360_tier_minutes = sum(item["estimated_i360_minutes"] or 0.0 for item in tier_blocks)
        i360_estimated_block_count = sum(
            1 for item in tier_blocks if item["has_i360_estimate"]
        )
        cumulative_minutes += tier_minutes
        tier_summaries.append(
            {
                "priority_tier": tier,
                "block_count": len(tier_blocks),
                "blocks": [item["block"] for item in tier_blocks],
                "total_minutes": tier_minutes,
                "total_hours": tier_minutes / 60.0,
                "buffered_total_minutes": buffered_tier_minutes,
                "buffered_total_hours": buffered_tier_minutes / 60.0,
                "i360_total_minutes": i360_tier_minutes,
                "i360_total_hours": i360_tier_minutes / 60.0,
                "i360_estimated_block_count": i360_estimated_block_count,
                "cumulative_minutes": cumulative_minutes,
                "cumulative_hours": cumulative_minutes / 60.0,
                "cumulative_buffered_minutes": sum(
                    item["buffered_flight_minutes"]
                    for item in ranked_blocks
                    if item["priority_tier"] <= tier
                ),
                "cumulative_buffered_hours": sum(
                    item["buffered_flight_hours"]
                    for item in ranked_blocks
                    if item["priority_tier"] <= tier
                ),
                "cumulative_i360_minutes": sum(
                    item["estimated_i360_minutes"] or 0.0
                    for item in ranked_blocks
                    if item["priority_tier"] <= tier
                ),
                "cumulative_i360_hours": sum(
                    item["estimated_i360_hours"] or 0.0
                    for item in ranked_blocks
                    if item["priority_tier"] <= tier
                ),
                "cumulative_i360_estimated_block_count": sum(
                    1
                    for item in ranked_blocks
                    if item["priority_tier"] <= tier and item["has_i360_estimate"]
                ),
            }
        )

    cadence_scenarios: list[dict[str, Any]] = []
    for weekly_hours in (8.0, 12.0, 16.0):
        weekly_minutes = weekly_hours * 60.0
        cadence_scenarios.append(
            {
                "weekly_hours_available": weekly_hours,
                "tiers": [
                    {
                        "priority_tier": item["priority_tier"],
                        "weeks_per_cycle": (
                            item["cumulative_minutes"] / weekly_minutes
                            if weekly_minutes
                            else 0.0
                        ),
                        "hours_per_cycle": item["cumulative_hours"],
                        "buffered_weeks_per_cycle": (
                            item["cumulative_buffered_minutes"] / weekly_minutes
                            if weekly_minutes
                            else 0.0
                        ),
                        "buffered_hours_per_cycle": item["cumulative_buffered_hours"],
                        "i360_weeks_per_cycle": (
                            item["cumulative_i360_minutes"] / weekly_minutes
                            if weekly_minutes
                            else 0.0
                        ),
                        "i360_hours_per_cycle": item["cumulative_i360_hours"],
                    }
                    for item in tier_summaries
                ],
            }
        )

    return {
        "calibration": calibration,
        "i360_calibration": i360_calibration,
        "sensor_blocks": sensor_blocks,
        "style_counts": dict(style_counts),
        "tier_summaries": tier_summaries,
        "cadence_scenarios": cadence_scenarios,
        "ranked_blocks": ranked_blocks,
    }


def main() -> None:
    """Write the refreshed planning payload to the checked-in field-capture cache."""
    payload = build_schedule_inputs()
    OUTPUT_JSON.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(OUTPUT_JSON)


if __name__ == "__main__":
    main()


if __name__ == "__main__":
    main()
