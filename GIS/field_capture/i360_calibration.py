"""i360 calibration helpers for field-capture schedule planning."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, cast

FIELD_CAPTURE_DIR = Path(__file__).resolve().parent
I360_REPORT_CANDIDATES = [
    FIELD_CAPTURE_DIR / "SORTED-i360-25-2026-03-06.txt",
    FIELD_CAPTURE_DIR / "SORTED-interval-check.txt",
]
I360_METADATA_DUMPS = FIELD_CAPTURE_DIR / "metadata_dumps"
I360_ACREAGE_CALIBRATION_EXCLUSIONS = {
    "H5": "checked-in clips are block-assigned but not validated full-block passes",
}
MANUAL_I360_OBSERVATIONS = {
    "H4": [
        {
            "distance_miles": 1.8,
            "pace_minutes_per_mile": 25.0,
            "source": "manual full-block walk covering H4",
            "use_for_calibration": True,
        }
    ]
}

POINT_CHUNK_RE = re.compile(
    r"^\s*-\s+sample(?:s)?\s+(?P<start>\d+)(?:\.\.(?P<end>\d+))?\s+->\s+"
    r"(?P<block>.+?)\s+\((?P<count>\d+)\s+sample[s]?\)$"
)


def parse_i360_report_candidates() -> dict[str, dict[str, Any]]:
    """Parse optional checked-in i360 block-assignment reports."""
    records: dict[str, dict[str, Any]] = {}
    for report_path in I360_REPORT_CANDIDATES:
        if not report_path.exists():
            continue

        current: dict[str, Any] | None = None
        section: str | None = None
        for raw_line in report_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.rstrip()
            if line.startswith("Set: "):
                set_path = line.removeprefix("Set: ").strip()
                file_name = Path(set_path).name
                current = {
                    "set": set_path,
                    "file_name": file_name,
                    "assigned_blocks": "UNKNOWN",
                    "video_point_chunks": [],
                    "report_path": report_path.name,
                }
                section = None
                records.setdefault(file_name, current)
                continue

            if current is None:
                continue

            if line.startswith("Assigned blocks: "):
                current["assigned_blocks"] = line.removeprefix("Assigned blocks: ").strip()
                section = None
                continue

            if line == "Video point chunks:":
                section = "video_point_chunks"
                continue

            if line == "Filename chunks:":
                section = "filename_chunks"
                continue

            if section != "video_point_chunks":
                continue

            match = POINT_CHUNK_RE.match(line)
            if match is None:
                if line and not line.startswith("  -"):
                    section = None
                continue

            start = int(match.group("start"))
            end = int(match.group("end") or start)
            current["video_point_chunks"].append(
                {
                    "start": start,
                    "end": end,
                    "block": match.group("block").strip(),
                    "count": int(match.group("count")),
                }
            )
    return records


def parse_i360_duration_dumps() -> dict[str, float]:
    """Load ffprobe-derived i360 clip durations from checked-in metadata dumps."""
    durations: dict[str, float] = {}
    if not I360_METADATA_DUMPS.exists():
        return durations

    for dump_path in sorted(I360_METADATA_DUMPS.glob("*.ffprobe.json")):
        payload = json.loads(dump_path.read_text(encoding="utf-8"))
        format_info = payload.get("format") or {}
        source_name = Path(str(format_info.get("filename") or "")).name
        duration_text = format_info.get("duration")
        if not duration_text or not source_name:
            continue
        try:
            duration_seconds = float(duration_text)
        except (TypeError, ValueError):
            continue
        durations[source_name] = duration_seconds
    return durations


def build_i360_calibration(
    blocks: dict[str, dict[str, Any]],
    *,
    drone_minutes_per_acre: float,
) -> dict[str, Any]:
    """Build the acreage-scaled i360 recording-rate calibration."""
    report_records = parse_i360_report_candidates()
    duration_seconds_by_file = parse_i360_duration_dumps()

    all_observations: list[dict[str, Any]] = []
    calibration_observations: list[dict[str, Any]] = []
    override_observations: list[dict[str, Any]] = []
    excluded_observations: list[dict[str, Any]] = []
    for file_name, duration_seconds in duration_seconds_by_file.items():
        report = report_records.get(file_name)
        if report is None:
            continue

        assigned_block = str(report.get("assigned_blocks") or "UNKNOWN")
        if assigned_block == "UNKNOWN" or assigned_block not in blocks:
            continue

        acres = float(blocks[assigned_block].get("acres") or 0.0)
        minutes = duration_seconds / 60.0
        point_chunks = list(report.get("video_point_chunks") or [])
        chunk_blocks = {
            chunk["block"] for chunk in point_chunks if chunk["block"] != "UNKNOWN"
        }
        has_unknown_chunks = any(chunk["block"] == "UNKNOWN" for chunk in point_chunks)
        single_block_observation = (
            bool(point_chunks) and len(chunk_blocks) == 1 and not has_unknown_chunks
        )

        observation = {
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
        all_observations.append(observation)
        exclusion_reason = I360_ACREAGE_CALIBRATION_EXCLUSIONS.get(assigned_block)
        if single_block_observation and acres > 0 and exclusion_reason is None:
            calibration_observations.append(observation)
            override_observations.append(observation)
        elif exclusion_reason is not None:
            excluded_observations.append(
                {
                    **observation,
                    "exclusion_reason": exclusion_reason,
                }
            )

    for block_name, observations in MANUAL_I360_OBSERVATIONS.items():
        if block_name not in blocks:
            continue

        acres = float(blocks[block_name].get("acres") or 0.0)
        if acres <= 0:
            continue

        for index, manual_observation in enumerate(observations, start=1):
            distance_value = manual_observation.get("distance_miles")
            pace_value = manual_observation.get("pace_minutes_per_mile")
            duration_value = manual_observation.get("duration_minutes")
            if isinstance(distance_value, int | float) and isinstance(pace_value, int | float):
                minutes = float(distance_value) * float(pace_value)
            elif isinstance(duration_value, int | float):
                minutes = float(duration_value)
            else:
                minutes = 0.0
            if minutes <= 0:
                continue

            use_for_calibration = bool(manual_observation.get("use_for_calibration", True))
            observation = {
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
                "source_note": str(manual_observation.get("source") or "manual observation"),
                "distance_miles": (
                    float(distance_value)
                    if isinstance(distance_value, int | float)
                    else None
                ),
                "pace_minutes_per_mile": (
                    float(pace_value) if isinstance(pace_value, int | float) else None
                ),
            }
            all_observations.append(observation)
            override_observations.append(observation)
            if use_for_calibration:
                calibration_observations.append(observation)

    total_minutes = sum(item["duration_minutes"] for item in calibration_observations)
    total_acres = sum(item["acres"] for item in calibration_observations)
    minutes_per_acre = total_minutes / total_acres if total_acres > 0 else 0.0

    by_block: dict[str, dict[str, Any]] = {}
    for observation in override_observations:
        block_name = observation["assigned_block"]
        block_entry = by_block.setdefault(
            block_name,
            {
                "block": block_name,
                "acres": observation["acres"],
                "observations": [],
            },
        )
        block_entry["observations"].append(observation)

    block_summaries: list[dict[str, Any]] = []
    for block_name in sorted(by_block):
        observations = by_block[block_name]["observations"]
        durations = [cast(float, item["duration_minutes"]) for item in observations]
        acres = float(by_block[block_name]["acres"])
        avg_minutes = sum(durations) / len(durations)
        block_summaries.append(
            {
                "block": block_name,
                "acres": acres,
                "observation_count": len(observations),
                "average_duration_minutes": avg_minutes,
                "min_duration_minutes": min(durations),
                "max_duration_minutes": max(durations),
                "minutes_per_acre": avg_minutes / acres if acres > 0 else 0.0,
                "file_names": [item["file_name"] for item in observations],
                "observation_sources": sorted(
                    {
                        str(item.get("observation_source") or "duration-dump")
                        for item in observations
                    }
                ),
                "source_notes": [
                    str(item.get("source_note") or "")
                    for item in observations
                    if item.get("source_note")
                ],
            }
        )

    observed_minutes_by_block = {
        item["block"]: float(item["average_duration_minutes"])
        for item in block_summaries
    }
    manual_observation_count = sum(
        1
        for item in all_observations
        if str(item.get("observation_source") or "") == "manual"
    )

    return {
        "report_candidates": [path.name for path in I360_REPORT_CANDIDATES if path.exists()],
        "duration_dump_count": len(duration_seconds_by_file),
        "observation_count": len(all_observations),
        "calibration_observation_count": len(calibration_observations),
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
        "excluded_observations": excluded_observations,
        "all_observations": all_observations,
        "notes": [
            (
                "Acreage scaling only uses videos whose GPS checkpoint chunks stay within a "
                "single block."
            ),
            (
                "Known full-block timings are used as exact per-block overrides when"
                " available."
            ),
            (
                "The checked-in H5 clips are excluded from acreage scaling because they are"
                " not "
                "validated full-block passes."
            ),
            (
                "The current acreage rate comes solely from the measured H4 full-block walk"
                " and should be replaced or averaged once more GPS-backed full-block passes"
                " are recorded."
            ),
        ],
    }
