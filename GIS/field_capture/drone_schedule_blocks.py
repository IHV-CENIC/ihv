"""Build calibrated and priority-ranked field-capture block records.

The schedule command supplies parsed GIS records and i360 calibration evidence. This module
owns drone calibration, block priority policy, and per-block drone/i360 effort estimates
without owning cumulative tier or weekly cadence calculations.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

NON_GRAPE_SENSOR_BLOCKS = frozenset({"I"})
REFERENCE_FLIGHT_MINUTES = {"P": 21.0, "Ca": 31.0}
TIME_BUFFER_MULTIPLIER = 1.5


def build_drone_calibration(
    blocks: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Compute the drone-minutes-per-acre baseline from reference block timings.

    Args:
        blocks: Parsed block metadata keyed by normalized block name.

    Returns:
        Calibration metadata containing the reference timings and derived acreage rate.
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


def build_ranked_blocks(
    blocks: dict[str, dict[str, Any]],
    sensor_blocks: dict[str, list[str]],
    *,
    drone_minutes_per_acre: float,
    i360_minutes_per_acre: float,
    observed_i360_minutes_by_block: dict[str, float],
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Rank blocks by sensor coverage, GIS style, and estimated capture effort.

    Args:
        blocks: Parsed block acreage and style metadata.
        sensor_blocks: Sensor names grouped by block.
        drone_minutes_per_acre: Drone duration estimate for blocks without measured timings.
        i360_minutes_per_acre: i360 duration estimate for blocks without observed timings.
        observed_i360_minutes_by_block: Measured i360 overrides keyed by block.

    Returns:
        Sorted block planning records and GIS style occurrence counts.
    """
    ranked_blocks: list[dict[str, Any]] = []
    style_counts: Counter[str] = Counter()
    for block_name, block_info in blocks.items():
        sensor_devices = sensor_blocks.get(block_name, [])
        style_class = str(block_info.get("style_class") or "other")
        style_counts[style_class] += 1
        priority_tier, priority_reason = _priority_for_block(
            block_name,
            sensor_devices=sensor_devices,
            style_class=style_class,
        )
        ranked_blocks.append(
            _build_ranked_block_record(
                block_name,
                block_info,
                sensor_devices=sensor_devices,
                style_class=style_class,
                priority_tier=priority_tier,
                priority_reason=priority_reason,
                drone_minutes_per_acre=drone_minutes_per_acre,
                i360_minutes_per_acre=i360_minutes_per_acre,
                observed_i360_minutes_by_block=observed_i360_minutes_by_block,
            )
        )

    ranked_blocks.sort(
        key=lambda item: (
            item["priority_tier"],
            -item["sensor_count"],
            -item["estimated_flight_minutes"],
            item["block"],
        )
    )
    return ranked_blocks, dict(style_counts)


def _priority_for_block(
    block_name: str,
    *,
    sensor_devices: list[str],
    style_class: str,
) -> tuple[int, str]:
    """Return the maintained capture tier and its report-facing explanation.

    Args:
        block_name: Normalized vineyard block name.
        sensor_devices: Devices assigned to the block.
        style_class: Normalized GIS style classification.

    Returns:
        Priority tier and the explanation stored in the planning payload.
    """
    if block_name in NON_GRAPE_SENSOR_BLOCKS:
        return 3, "non-bearing block despite installed sensors"
    if sensor_devices:
        return 1, "sensor block"
    if style_class == "green-shaded":
        return 2, "green shading in GIS"
    return 3, "red-outline or otherwise lower-priority block"


def _build_ranked_block_record(
    block_name: str,
    block_info: dict[str, Any],
    *,
    sensor_devices: list[str],
    style_class: str,
    priority_tier: int,
    priority_reason: str,
    drone_minutes_per_acre: float,
    i360_minutes_per_acre: float,
    observed_i360_minutes_by_block: dict[str, float],
) -> dict[str, Any]:
    """Build one block estimate while preserving measured timing overrides.

    Args:
        block_name: Normalized vineyard block name.
        block_info: Parsed acreage and GIS metadata for the block.
        sensor_devices: Devices assigned to the block.
        style_class: Normalized GIS style classification.
        priority_tier: Maintained capture priority.
        priority_reason: Report-facing explanation for the priority.
        drone_minutes_per_acre: Drone duration estimate for unmeasured blocks.
        i360_minutes_per_acre: i360 duration estimate for unmeasured blocks.
        observed_i360_minutes_by_block: Measured i360 overrides keyed by block.

    Returns:
        JSON-serializable drone and i360 estimates for the block.
    """
    acres = float(block_info.get("acres") or 0.0)
    estimated_flight_minutes = REFERENCE_FLIGHT_MINUTES.get(block_name)
    if estimated_flight_minutes is None:
        estimated_flight_minutes = (
            acres * drone_minutes_per_acre if drone_minutes_per_acre else 0.0
        )
    estimated_i360_minutes = observed_i360_minutes_by_block.get(block_name)
    if estimated_i360_minutes is None:
        estimated_i360_minutes = (
            acres * i360_minutes_per_acre if i360_minutes_per_acre else None
        )
    return {
        "block": block_name,
        "acres": acres,
        "sensor_count": len(sensor_devices),
        "sensor_devices": sensor_devices,
        "style_class": style_class,
        "priority_tier": priority_tier,
        "priority_reason": priority_reason,
        "estimated_flight_minutes": estimated_flight_minutes,
        "estimated_flight_hours": (
            estimated_flight_minutes / 60.0 if estimated_flight_minutes else 0.0
        ),
        "buffered_flight_minutes": estimated_flight_minutes * TIME_BUFFER_MULTIPLIER,
        "buffered_flight_hours": (
            estimated_flight_minutes * TIME_BUFFER_MULTIPLIER / 60.0
            if estimated_flight_minutes
            else 0.0
        ),
        "estimated_i360_minutes": estimated_i360_minutes,
        "estimated_i360_hours": (
            estimated_i360_minutes / 60.0 if estimated_i360_minutes is not None else None
        ),
        "has_i360_estimate": estimated_i360_minutes is not None,
    }


__all__ = ["build_drone_calibration", "build_ranked_blocks"]
