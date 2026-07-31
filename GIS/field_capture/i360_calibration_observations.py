"""Normalize i360 timing evidence and apply acreage-calibration eligibility policy.

The file-source owner parses optional reports and ffprobe dumps. This module combines those
records with maintained manual observations, classifies which timings may influence the global
acreage rate, and keeps exact block overrides separate from excluded evidence.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any


I360_ACREAGE_CALIBRATION_EXCLUSIONS = {
    "H5": "checked-in clips are block-assigned but not validated full-block passes",
}
MANUAL_I360_OBSERVATIONS = {
    "H4": (
        {
            "distance_miles": 1.8,
            "pace_minutes_per_mile": 25.0,
            "source": "manual full-block walk covering H4",
            "use_for_calibration": True,
        },
    )
}


@dataclass(frozen=True)
class I360CalibrationEvidence:
    """Classified i360 observations consumed by planner report construction.

    Attributes:
        all_observations: Every usable report-backed or manual timing observation.
        calibration_observations: Full-block observations included in the acreage rate.
        override_observations: Full-block timings used as exact per-block estimates.
        excluded_observations: Report-backed timings retained with an exclusion reason.
    """

    all_observations: tuple[dict[str, Any], ...]
    calibration_observations: tuple[dict[str, Any], ...]
    override_observations: tuple[dict[str, Any], ...]
    excluded_observations: tuple[dict[str, Any], ...]


def collect_i360_calibration_evidence(
    blocks: Mapping[str, Mapping[str, Any]],
    *,
    report_records: Mapping[str, Mapping[str, Any]],
    duration_seconds_by_file: Mapping[str, float],
    acreage_exclusions: Mapping[str, str] = I360_ACREAGE_CALIBRATION_EXCLUSIONS,
    manual_observations: Mapping[
        str, Sequence[Mapping[str, object]]
    ] = MANUAL_I360_OBSERVATIONS,
) -> I360CalibrationEvidence:
    """Normalize and classify report-backed and manual i360 timing evidence.

    Args:
        blocks: Vineyard block metadata keyed by normalized block name.
        report_records: Parsed block-assignment reports keyed by source filename.
        duration_seconds_by_file: Valid ffprobe durations keyed by source filename.
        acreage_exclusions: Block-specific reasons that prevent report timings from influencing
            acreage calibration.
        manual_observations: Maintained full-block timing evidence keyed by block name.

    Returns:
        Immutable observation collections for calibration, override, exclusion, and reporting
        consumers.
    """

    all_observations: list[dict[str, Any]] = []
    calibration_observations: list[dict[str, Any]] = []
    override_observations: list[dict[str, Any]] = []
    excluded_observations: list[dict[str, Any]] = []

    for file_name, duration_seconds in duration_seconds_by_file.items():
        report = report_records.get(file_name)
        if report is None:
            continue
        observation = _report_observation(
            file_name,
            duration_seconds=duration_seconds,
            report=report,
            blocks=blocks,
        )
        if observation is None:
            continue

        all_observations.append(observation)
        exclusion_reason = acreage_exclusions.get(str(observation["assigned_block"]))
        if (
            observation["single_block_observation"]
            and observation["acres"] > 0
            and exclusion_reason is None
        ):
            calibration_observations.append(observation)
            override_observations.append(observation)
        elif exclusion_reason is not None:
            excluded_observations.append(
                {
                    **observation,
                    "exclusion_reason": exclusion_reason,
                }
            )

    for observation, use_for_calibration in _normalized_manual_observations(
        blocks,
        manual_observations,
    ):
        all_observations.append(observation)
        override_observations.append(observation)
        if use_for_calibration:
            calibration_observations.append(observation)

    return I360CalibrationEvidence(
        all_observations=tuple(all_observations),
        calibration_observations=tuple(calibration_observations),
        override_observations=tuple(override_observations),
        excluded_observations=tuple(excluded_observations),
    )


def _report_observation(
    file_name: str,
    *,
    duration_seconds: float,
    report: Mapping[str, Any],
    blocks: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any] | None:
    """Return one normalized report-backed observation when its block is known."""

    assigned_block = str(report.get("assigned_blocks") or "UNKNOWN")
    if assigned_block == "UNKNOWN" or assigned_block not in blocks:
        return None

    acres = float(blocks[assigned_block].get("acres") or 0.0)
    minutes = duration_seconds / 60.0
    point_chunks = list(report.get("video_point_chunks") or [])
    chunk_blocks = {chunk["block"] for chunk in point_chunks if chunk["block"] != "UNKNOWN"}
    has_unknown_chunks = any(chunk["block"] == "UNKNOWN" for chunk in point_chunks)
    single_block_observation = (
        bool(point_chunks) and len(chunk_blocks) == 1 and not has_unknown_chunks
    )
    return {
        "file_name": file_name,
        "report_path": report.get("report_path"),
        "assigned_block": assigned_block,
        "acres": acres,
        "duration_seconds": duration_seconds,
        "duration_minutes": minutes,
        "point_chunk_count": len(point_chunks),
        "single_block_observation": single_block_observation,
        "minutes_per_acre": minutes / acres if acres > 0 else 0.0,
    }


def _normalized_manual_observations(
    blocks: Mapping[str, Mapping[str, Any]],
    manual_observations: Mapping[str, Sequence[Mapping[str, object]]],
) -> list[tuple[dict[str, Any], bool]]:
    """Return usable manual observations paired with acreage-calibration eligibility."""

    normalized: list[tuple[dict[str, Any], bool]] = []
    for block_name, observations in manual_observations.items():
        if block_name not in blocks:
            continue
        acres = float(blocks[block_name].get("acres") or 0.0)
        if acres <= 0:
            continue

        for index, manual_observation in enumerate(observations, start=1):
            minutes = _manual_duration_minutes(manual_observation)
            if minutes <= 0:
                continue
            normalized.append(
                (
                    _manual_observation(
                        block_name,
                        index=index,
                        acres=acres,
                        minutes=minutes,
                        source=manual_observation,
                    ),
                    bool(manual_observation.get("use_for_calibration", True)),
                )
            )
    return normalized


def _manual_duration_minutes(observation: Mapping[str, object]) -> float:
    """Return a manual duration from distance and pace or an explicit minute value."""

    distance_value = observation.get("distance_miles")
    pace_value = observation.get("pace_minutes_per_mile")
    duration_value = observation.get("duration_minutes")
    if isinstance(distance_value, int | float) and isinstance(pace_value, int | float):
        return float(distance_value) * float(pace_value)
    if isinstance(duration_value, int | float):
        return float(duration_value)
    return 0.0


def _manual_observation(
    block_name: str,
    *,
    index: int,
    acres: float,
    minutes: float,
    source: Mapping[str, object],
) -> dict[str, Any]:
    """Build the stable planner record for one validated manual timing."""

    distance_value = source.get("distance_miles")
    pace_value = source.get("pace_minutes_per_mile")
    return {
        "file_name": f"manual:{block_name}:{index}",
        "report_path": None,
        "assigned_block": block_name,
        "acres": acres,
        "duration_seconds": minutes * 60.0,
        "duration_minutes": minutes,
        "point_chunk_count": 0,
        "single_block_observation": True,
        "minutes_per_acre": minutes / acres,
        "observation_source": "manual",
        "source_note": str(source.get("source") or "manual observation"),
        "distance_miles": (
            float(distance_value) if isinstance(distance_value, int | float) else None
        ),
        "pace_minutes_per_mile": (
            float(pace_value) if isinstance(pace_value, int | float) else None
        ),
    }


__all__ = [
    "I360CalibrationEvidence",
    "collect_i360_calibration_evidence",
]
