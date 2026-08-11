"""Aggregate ranked field-capture blocks into tier and weekly cadence records."""

from __future__ import annotations

from typing import Any

PRIORITY_TIERS = (1, 2, 3)
WEEKLY_HOURS_SCENARIOS = (8.0, 12.0, 16.0)


def build_tier_summaries(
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


def build_cadence_scenarios(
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


__all__ = ["build_cadence_scenarios", "build_tier_summaries"]
