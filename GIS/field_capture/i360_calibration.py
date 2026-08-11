"""Compose i360 calibration sources, observation policy, and planner reporting.

Direct report and duration owners read optional checked-in evidence, the observation owner
normalizes and classifies usable timings, and the reporting owner builds the stable
schedule-planner payload. This module is the only composition boundary between those owners.
"""

from __future__ import annotations

from typing import Any

from GIS.field_capture.i360_calibration_observations import (
    collect_i360_calibration_evidence,
)
from GIS.field_capture.i360_calibration_reporting import build_i360_calibration_report
from GIS.field_capture.i360_duration_sources import parse_i360_duration_dumps
from GIS.field_capture.i360_report_sources import (
    I360_REPORT_CANDIDATES,
    parse_i360_report_candidates,
)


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
    evidence = collect_i360_calibration_evidence(
        blocks,
        report_records=report_records,
        duration_seconds_by_file=duration_seconds_by_file,
    )
    return build_i360_calibration_report(
        evidence,
        report_candidate_names=[path.name for path in I360_REPORT_CANDIDATES if path.exists()],
        duration_dump_count=len(duration_seconds_by_file),
        drone_minutes_per_acre=drone_minutes_per_acre,
    )


__all__ = ["build_i360_calibration"]
