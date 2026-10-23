"""Build complete i360 schedule calibration from optional reports and duration dumps.

Private classified evidence binds acreage eligibility, exact block overrides, exclusions,
and report construction. Report parsing and ffprobe duration loading retain direct owners.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from GIS.field_capture.i360_duration_sources import parse_i360_duration_dumps
from GIS.field_capture.i360_report_sources import (
    I360_REPORT_CANDIDATES,
    parse_i360_report_candidates,
)


_I360_ACREAGE_CALIBRATION_EXCLUSIONS = {
    "H5": "checked-in clips are block-assigned but not validated full-block passes",
}
_MANUAL_I360_OBSERVATIONS = {
    "H4": (
        {
            "distance_miles": 1.8,
            "pace_minutes_per_mile": 25.0,
            "source": "manual full-block walk covering H4",
            "use_for_calibration": True,
        },
    )
}


_CALIBRATION_NOTES = (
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


@dataclass(frozen=True)
class _CalibrationEvidence:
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

    @classmethod
    def collect(
        cls,
        blocks: Mapping[str, Mapping[str, Any]],
        *,
        report_records: Mapping[str, Mapping[str, Any]],
        duration_seconds_by_file: Mapping[str, float],
    ) -> _CalibrationEvidence:
        """Normalize and classify report-backed and manual i360 timing evidence.

        Args:
            blocks: Vineyard block metadata keyed by normalized block name.
            report_records: Parsed block-assignment reports keyed by source filename.
            duration_seconds_by_file: Valid ffprobe durations keyed by source filename.

        Returns:
            Classified observations for calibration, exact overrides, exclusions, and
            report construction.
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
            exclusion_reason = _I360_ACREAGE_CALIBRATION_EXCLUSIONS.get(
                str(observation["assigned_block"])
            )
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
            _MANUAL_I360_OBSERVATIONS,
        ):
            all_observations.append(observation)
            override_observations.append(observation)
            if use_for_calibration:
                calibration_observations.append(observation)

        return cls(
            all_observations=tuple(all_observations),
            calibration_observations=tuple(calibration_observations),
            override_observations=tuple(override_observations),
            excluded_observations=tuple(excluded_observations),
        )

    def report(
        self,
        *,
        report_candidate_names: Sequence[str],
        duration_dump_count: int,
        drone_minutes_per_acre: float,
    ) -> dict[str, Any]:
        """Build the planner-facing i360 calibration report.

        Args:
            report_candidate_names: Existing checked-in report filenames in configured order.
            duration_dump_count: Number of valid ffprobe duration records loaded by the source
                owner.
            drone_minutes_per_acre: Measured drone rate used for the relative i360 comparison.

        Returns:
            Stable calibration totals, block overrides, source evidence, exclusions, and notes.
        """

        total_minutes = sum(item["duration_minutes"] for item in self.calibration_observations)
        total_acres = sum(item["acres"] for item in self.calibration_observations)
        minutes_per_acre = total_minutes / total_acres if total_acres > 0 else 0.0
        block_summaries = _observed_block_summaries(self.override_observations)
        observed_minutes_by_block = {
            item["block"]: float(item["average_duration_minutes"]) for item in block_summaries
        }
        manual_observation_count = sum(
            1
            for item in self.all_observations
            if str(item.get("observation_source") or "") == "manual"
        )

        return {
            "report_candidates": list(report_candidate_names),
            "duration_dump_count": duration_dump_count,
            "observation_count": len(self.all_observations),
            "calibration_observation_count": len(self.calibration_observations),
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
            "excluded_observations": list(self.excluded_observations),
            "all_observations": list(self.all_observations),
            "notes": list(_CALIBRATION_NOTES),
        }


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


def build_i360_calibration(
    blocks: dict[str, dict[str, Any]],
    *,
    drone_minutes_per_acre: float,
) -> dict[str, Any]:
    """Build the acreage-scaled i360 recording-rate calibration for schedule planning.

    Args:
        blocks: Parsed vineyard block metadata keyed by normalized block name.
        drone_minutes_per_acre: Measured drone rate used to calculate the relative i360 rate.

    Returns:
        The planner-facing calibration payload with source evidence, accepted and excluded
        observations, per-block overrides, and the derived recording rate.
    """

    report_records = parse_i360_report_candidates()
    duration_seconds_by_file = parse_i360_duration_dumps()
    evidence = _CalibrationEvidence.collect(
        blocks,
        report_records=report_records,
        duration_seconds_by_file=duration_seconds_by_file,
    )
    return evidence.report(
        report_candidate_names=[path.name for path in I360_REPORT_CANDIDATES if path.exists()],
        duration_dump_count=len(duration_seconds_by_file),
        drone_minutes_per_acre=drone_minutes_per_acre,
    )


__all__ = ["build_i360_calibration"]
