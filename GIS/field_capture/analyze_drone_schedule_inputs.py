"""Build cached planning inputs for the GIS field capture schedule.

This helper reads the checked-in GIS sensor/block assets plus optional local i360 calibration
artifacts under ``GIS/field_capture/`` and writes a consolidated JSON payload that the
field-planning notes can reference directly.

Example:
    python GIS/field_capture/analyze_drone_schedule_inputs.py
"""

from __future__ import annotations

import csv
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, cast


FIELD_CAPTURE_DIR = Path(__file__).resolve().parent
GIS_DIR = FIELD_CAPTURE_DIR.parent
REPO_ROOT = GIS_DIR.parent
SENSOR_CSV = GIS_DIR / "IHV Sensors.csv"
KMZ_DOC = FIELD_CAPTURE_DIR / "IHV_doc.kml"
OUTPUT_JSON = FIELD_CAPTURE_DIR / "drone_schedule_inputs.json"
NON_GRAPE_SENSOR_BLOCKS = {"I"}
REFERENCE_FLIGHT_MINUTES = {"P": 21.0, "Ca": 31.0}
TIME_BUFFER_MULTIPLIER = 1.5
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

KML_NS = {"kml": "http://www.opengis.net/kml/2.2"}
POINT_CHUNK_RE = re.compile(
    r"^\s*-\s+sample(?:s)?\s+(?P<start>\d+)(?:\.\.(?P<end>\d+))?\s+->\s+"
    r"(?P<block>.+?)\s+\((?P<count>\d+)\s+sample[s]?\)$"
)


def normalize_block(value: str) -> str:
    """Collapse repeated whitespace inside a block label.

    Args:
        value: Raw block label text from CSV, KML, or report inputs.

    Returns:
        The normalized block label with leading/trailing whitespace removed
        and internal runs of whitespace collapsed to single spaces.
    """
    return " ".join(value.strip().split())


def parse_sensor_blocks() -> dict[str, list[str]]:
    """Load the current sensor-to-block assignments from the GIS CSV export.

    Returns:
        A block-name keyed mapping of installed sensor device names,
        excluding empty rows and the non-vineyard ``Office`` entry.
    """
    by_block: dict[str, list[str]] = defaultdict(list)
    with SENSOR_CSV.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            block = normalize_block(str(row.get("Block") or ""))
            device_name = str(row.get("Device Name") or "").strip()
            if not block or not device_name or block.lower() == "office":
                continue
            by_block[block].append(device_name)
    return dict(sorted(by_block.items()))


def parse_style_color(document: ET.Element, style_url: str) -> dict[str, Any]:
    """Resolve the line and polygon colors for a KML style reference.

    Args:
        document: KML ``Document`` element that owns the style definitions.
        style_url: Style or style-map reference from a placemark.

    Returns:
        A dictionary containing the normalized line color, polygon color,
        and fill flag. Returns an empty mapping when the referenced style
        cannot be resolved.
    """
    style_ref = style_url.strip().lstrip("#")
    style_map = document.find(f"kml:StyleMap[@id='{style_ref}']", KML_NS)
    if style_map is not None:
        normal_pair = style_map.find("kml:Pair[kml:key='normal']/kml:styleUrl", KML_NS)
        if normal_pair is not None and normal_pair.text:
            return parse_style_color(document, normal_pair.text)

    style = document.find(f"kml:Style[@id='{style_ref}']", KML_NS)
    if style is None:
        return {}

    line_color = style.findtext("kml:LineStyle/kml:color", default="", namespaces=KML_NS)
    poly_color = style.findtext("kml:PolyStyle/kml:color", default="", namespaces=KML_NS)
    fill_text = style.findtext("kml:PolyStyle/kml:fill", default="", namespaces=KML_NS)
    return {
        "line_color": line_color.strip(),
        "poly_color": poly_color.strip(),
        "fill": fill_text.strip(),
    }


def classify_style(style: dict[str, Any]) -> str:
    """Bucket a resolved KML style into the planning categories used by the schedule.

    Args:
        style: Style dictionary returned by :func:`parse_style_color`.

    Returns:
        One of ``red-outline``, ``green-shaded``, or ``other``.
    """
    line_color = str(style.get("line_color") or "").lower()
    poly_color = str(style.get("poly_color") or "").lower()
    fill = str(style.get("fill") or "")
    if line_color == "ff0000ff" and fill == "0":
        return "red-outline"
    if line_color in {"ff06ff21", "ff00f600"} or poly_color in {
        "80ffff20",
        "8006ff21",
        "8000ff14",
    }:
        return "green-shaded"
    return "other"


def parse_blocks() -> dict[str, dict[str, Any]]:
    """Extract per-block acreage and style metadata from the checked-in KML document.

    Returns:
        A block-name keyed mapping containing acreage, raw style data, derived style class, and
        the placemark count observed for each retained block.
    """
    tree = ET.parse(KMZ_DOC)
    root = tree.getroot()
    blocks: dict[str, dict[str, Any]] = {}
    for document in root.findall("./kml:Folder/kml:Document", KML_NS):
        placemarks = document.findall("kml:Placemark", KML_NS)
        if not placemarks:
            continue

        block_placemark = None
        for placemark in placemarks:
            name = normalize_block(
                placemark.findtext("kml:name", default="", namespaces=KML_NS)
            )
            if not name:
                continue
            if "/" in name or name.lower().startswith("photo "):
                continue
            if any(char.isdigit() for char in name) or len(name) <= 12:
                pass
            if name.endswith(".kml"):
                continue
            if placemark.find("kml:MultiGeometry", KML_NS) is not None:
                block_placemark = placemark
                break
        if block_placemark is None:
            continue

        block_name = normalize_block(
            block_placemark.findtext("kml:name", default="", namespaces=KML_NS)
        )
        if not block_name:
            continue

        style_url = block_placemark.findtext("kml:styleUrl", default="", namespaces=KML_NS)
        style = parse_style_color(document, style_url)
        simple_data_values: dict[str, str] = {}
        for simple_data in block_placemark.findall(".//kml:SimpleData", KML_NS):
            key = str(simple_data.get("name") or "")
            if not key:
                continue
            simple_data_values[key] = (simple_data.text or "").strip()

        acres_text = (
            simple_data_values.get("Acres_Calc")
            or simple_data_values.get("ACRAREA")
            or simple_data_values.get("ACRES")
            or ""
        )
        try:
            acres = float(acres_text)
        except ValueError:
            acres = 0.0

        blocks[block_name] = {
            "acres": acres,
            "style": style,
            "style_class": classify_style(style),
            "placemark_count": len(placemarks),
        }
    return dict(sorted(blocks.items()))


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


def parse_i360_report_candidates() -> dict[str, dict[str, Any]]:
    """Parse the optional checked-in i360 block-assignment reports.

    Returns:
        A filename keyed mapping describing the assigned block and any extracted video point
        chunk observations for each report entry that could be parsed.
    """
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

            if section == "video_point_chunks":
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
    """Load ffprobe-derived i360 clip durations from the checked-in metadata dumps.

    Returns:
        A source-filename keyed mapping of clip duration in seconds.
    """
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


def build_i360_calibration(blocks: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Build the acreage-scaled i360 recording-rate calibration.

    Args:
        blocks: Parsed block metadata keyed by normalized block name.

    Returns:
        Calibration metadata covering observed clip durations, manual overrides, excluded
        observations, and the derived i360 minutes-per-acre rate used for planning estimates.
    """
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
        durations = [
            cast(float, item["duration_minutes"])
            for item in observations
        ]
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
            minutes_per_acre / build_calibration(blocks)["minutes_per_acre"]
            if build_calibration(blocks)["minutes_per_acre"]
            else 0.0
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
    i360_calibration = build_i360_calibration(blocks)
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
            est_i360_minutes = (
                acres * i360_minutes_per_acre if i360_minutes_per_acre else None
            )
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
        i360_tier_minutes = sum(
            item["estimated_i360_minutes"] or 0.0 for item in tier_blocks
        )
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
