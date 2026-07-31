"""Build pure drone and i360 field-capture schedule planning records.

The source command in :mod:`GIS.field_capture.analyze_drone_schedule_inputs` supplies parsed
GIS records and calibration evidence. This module owns the stable block ranking, priority-tier
aggregation, and weekly cadence policy used in the checked-in planning payload.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

NON_GRAPE_SENSOR_BLOCKS = frozenset({"I"})
REFERENCE_FLIGHT_MINUTES = {"P": 21.0, "Ca": 31.0}
TIME_BUFFER_MULTIPLIER = 1.5
PRIORITY_TIERS = (1, 2, 3)
WEEKLY_HOURS_SCENARIOS = (8.0, 12.0, 16.0)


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


def build_schedule_plan(
    *,
    blocks: dict[str, dict[str, Any]],
    sensor_blocks: dict[str, list[str]],
    calibration: dict[str, Any],
    i360_calibration: dict[str, Any],
) -> dict[str, Any]:
    """Build the stable ranked-block, tier-summary, and cadence payload.

    Args:
        blocks: Parsed block acreage and GIS style metadata.
        sensor_blocks: Sensor device names grouped by normalized block.
        calibration: Drone timing calibration from :func:`build_drone_calibration`.
        i360_calibration: i360 timing calibration and observed per-block overrides.

    Returns:
        JSON-serializable planning records in the order consumed by field-capture notes.

    Examples:
        >>> plan = build_schedule_plan(
        ...     blocks={"A": {"acres": 1.0, "style_class": "green-shaded"}},
        ...     sensor_blocks={},
        ...     calibration={"minutes_per_acre": 2.0},
        ...     i360_calibration={},
        ... )
        >>> plan["ranked_blocks"][0]["priority_tier"]
        2
    """
    ranked_blocks, style_counts = _build_ranked_blocks(
        blocks,
        sensor_blocks,
        drone_minutes_per_acre=float(calibration.get("minutes_per_acre") or 0.0),
        i360_minutes_per_acre=float(i360_calibration.get("minutes_per_acre") or 0.0),
        observed_i360_minutes_by_block={
            str(block_name): float(minutes)
            for block_name, minutes in (
                i360_calibration.get("observed_minutes_by_block") or {}
            ).items()
        },
    )
    tier_summaries = _build_tier_summaries(ranked_blocks)
    return {
        "calibration": calibration,
        "i360_calibration": i360_calibration,
        "sensor_blocks": sensor_blocks,
        "style_counts": style_counts,
        "tier_summaries": tier_summaries,
        "cadence_scenarios": _build_cadence_scenarios(tier_summaries),
        "ranked_blocks": ranked_blocks,
    }


def _build_ranked_blocks(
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


def _build_tier_summaries(
    ranked_blocks: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Aggregate ranked blocks into cumulative priority-tier summaries.

    Args:
        ranked_blocks: Block records sorted in capture priority order.

    Returns:
        One current and cumulative effort summary per maintained priority tier.
    """
    tier_summaries: list[dict[str, Any]] = []
    cumulative_minutes = 0.0
    for tier in PRIORITY_TIERS:
        tier_blocks = [item for item in ranked_blocks if item["priority_tier"] == tier]
        tier_minutes = sum(item["estimated_flight_minutes"] for item in tier_blocks)
        cumulative_minutes += tier_minutes
        tier_summaries.append(
            _build_tier_summary(
                tier,
                tier_blocks=tier_blocks,
                ranked_blocks=ranked_blocks,
                tier_minutes=tier_minutes,
                cumulative_minutes=cumulative_minutes,
            )
        )
    return tier_summaries


def _build_tier_summary(
    tier: int,
    *,
    tier_blocks: list[dict[str, Any]],
    ranked_blocks: list[dict[str, Any]],
    tier_minutes: float,
    cumulative_minutes: float,
) -> dict[str, Any]:
    """Build totals for one tier and every tier at or above its priority.

    Args:
        tier: Priority tier being summarized.
        tier_blocks: Ranked records assigned to the current tier.
        ranked_blocks: All ranked records used for cumulative totals.
        tier_minutes: Drone minutes for the current tier.
        cumulative_minutes: Drone minutes through the current tier.

    Returns:
        Current-tier and cumulative drone and i360 effort totals.
    """
    buffered_tier_minutes = sum(item["buffered_flight_minutes"] for item in tier_blocks)
    i360_tier_minutes = sum(item["estimated_i360_minutes"] or 0.0 for item in tier_blocks)
    cumulative_blocks = [item for item in ranked_blocks if item["priority_tier"] <= tier]
    return {
        "priority_tier": tier,
        "block_count": len(tier_blocks),
        "blocks": [item["block"] for item in tier_blocks],
        "total_minutes": tier_minutes,
        "total_hours": tier_minutes / 60.0,
        "buffered_total_minutes": buffered_tier_minutes,
        "buffered_total_hours": buffered_tier_minutes / 60.0,
        "i360_total_minutes": i360_tier_minutes,
        "i360_total_hours": i360_tier_minutes / 60.0,
        "i360_estimated_block_count": sum(
            1 for item in tier_blocks if item["has_i360_estimate"]
        ),
        "cumulative_minutes": cumulative_minutes,
        "cumulative_hours": cumulative_minutes / 60.0,
        "cumulative_buffered_minutes": sum(
            item["buffered_flight_minutes"] for item in cumulative_blocks
        ),
        "cumulative_buffered_hours": sum(
            item["buffered_flight_hours"] for item in cumulative_blocks
        ),
        "cumulative_i360_minutes": sum(
            item["estimated_i360_minutes"] or 0.0 for item in cumulative_blocks
        ),
        "cumulative_i360_hours": sum(
            item["estimated_i360_hours"] or 0.0 for item in cumulative_blocks
        ),
        "cumulative_i360_estimated_block_count": sum(
            1 for item in cumulative_blocks if item["has_i360_estimate"]
        ),
    }


def _build_cadence_scenarios(
    tier_summaries: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Convert cumulative tier effort into maintained weekly-hour scenarios.

    Args:
        tier_summaries: Cumulative effort records in priority order.

    Returns:
        Cycle-duration estimates for each maintained weekly-hour budget.
    """
    cadence_scenarios: list[dict[str, Any]] = []
    for weekly_hours in WEEKLY_HOURS_SCENARIOS:
        weekly_minutes = weekly_hours * 60.0
        cadence_scenarios.append(
            {
                "weekly_hours_available": weekly_hours,
                "tiers": [
                    {
                        "priority_tier": item["priority_tier"],
                        "weeks_per_cycle": item["cumulative_minutes"] / weekly_minutes,
                        "hours_per_cycle": item["cumulative_hours"],
                        "buffered_weeks_per_cycle": (
                            item["cumulative_buffered_minutes"] / weekly_minutes
                        ),
                        "buffered_hours_per_cycle": item["cumulative_buffered_hours"],
                        "i360_weeks_per_cycle": (
                            item["cumulative_i360_minutes"] / weekly_minutes
                        ),
                        "i360_hours_per_cycle": item["cumulative_i360_hours"],
                    }
                    for item in tier_summaries
                ],
            }
        )
    return cadence_scenarios


__all__ = ["build_drone_calibration", "build_schedule_plan"]
