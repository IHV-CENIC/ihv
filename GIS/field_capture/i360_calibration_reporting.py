"""Aggregate classified i360 observations into the stable schedule-planner payload."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from GIS.field_capture.i360_calibration_observations import I360CalibrationEvidence


CALIBRATION_NOTES = (
    (
        "Acreage scaling only uses videos whose GPS checkpoint chunks stay within a single "
        "block."
    ),
    "Known full-block timings are used as exact per-block overrides when available.",
    (
        "The checked-in H5 clips are excluded from acreage scaling because they are not "
        "validated full-block passes."
    ),
    (
        "The current acreage rate comes solely from the measured H4 full-block walk and "
        "should be replaced or averaged once more GPS-backed full-block passes are recorded."
    ),
)


def build_i360_calibration_report(
    evidence: I360CalibrationEvidence,
    *,
    report_candidate_names: Sequence[str],
    duration_dump_count: int,
    drone_minutes_per_acre: float,
) -> dict[str, Any]:
    """Build the planner-facing i360 calibration report.

    Args:
        evidence: Normalized observations separated by calibration and override eligibility.
        report_candidate_names: Existing checked-in report filenames in configured order.
        duration_dump_count: Number of valid ffprobe duration records loaded by the source
            owner.
        drone_minutes_per_acre: Measured drone rate used for the relative i360 comparison.

    Returns:
        Stable calibration totals, block overrides, source evidence, exclusions, and notes.
    """

    total_minutes = sum(item["duration_minutes"] for item in evidence.calibration_observations)
    total_acres = sum(item["acres"] for item in evidence.calibration_observations)
    minutes_per_acre = total_minutes / total_acres if total_acres > 0 else 0.0
    block_summaries = _observed_block_summaries(evidence.override_observations)
    observed_minutes_by_block = {
        item["block"]: float(item["average_duration_minutes"]) for item in block_summaries
    }
    manual_observation_count = sum(
        1
        for item in evidence.all_observations
        if str(item.get("observation_source") or "") == "manual"
    )

    return {
        "report_candidates": list(report_candidate_names),
        "duration_dump_count": duration_dump_count,
        "observation_count": len(evidence.all_observations),
        "calibration_observation_count": len(evidence.calibration_observations),
        "manual_observation_count": manual_observation_count,
        "observed_override_block_count": len(observed_minutes_by_block),
        "minutes_per_acre": minutes_per_acre,
        "total_minutes": total_minutes,
        "total_acres": total_acres,
        "relative_to_drone_rate": (
            minutes_per_acre / drone_minutes_per_acre if drone_minutes_per_acre else 0.0
        ),
        "observed_blocks": block_summaries,
        "observed_minutes_by_block": observed_minutes_by_block,
        "excluded_observations": list(evidence.excluded_observations),
        "all_observations": list(evidence.all_observations),
        "notes": list(CALIBRATION_NOTES),
    }


def _observed_block_summaries(
    observations: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Aggregate exact override timings into stable block-name order."""

    by_block: dict[str, dict[str, Any]] = {}
    for observation in observations:
        block_name = str(observation["assigned_block"])
        block_entry = by_block.setdefault(
            block_name,
            {
                "block": block_name,
                "acres": observation["acres"],
                "observations": [],
            },
        )
        block_entry["observations"].append(observation)

    summaries: list[dict[str, Any]] = []
    for block_name in sorted(by_block):
        block_observations = by_block[block_name]["observations"]
        durations = [float(item["duration_minutes"]) for item in block_observations]
        acres = float(by_block[block_name]["acres"])
        average_minutes = sum(durations) / len(durations)
        summaries.append(
            {
                "block": block_name,
                "acres": acres,
                "observation_count": len(block_observations),
                "average_duration_minutes": average_minutes,
                "min_duration_minutes": min(durations),
                "max_duration_minutes": max(durations),
                "minutes_per_acre": average_minutes / acres if acres > 0 else 0.0,
                "file_names": [item["file_name"] for item in block_observations],
                "observation_sources": sorted(
                    {
                        str(item.get("observation_source") or "duration-dump")
                        for item in block_observations
                    }
                ),
                "source_notes": [
                    str(item.get("source_note") or "")
                    for item in block_observations
                    if item.get("source_note")
                ],
            }
        )
    return summaries


__all__ = ["build_i360_calibration_report"]
