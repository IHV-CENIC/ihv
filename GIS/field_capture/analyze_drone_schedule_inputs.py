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
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from GIS.field_capture.i360_calibration import build_i360_calibration
from GIS.kmz.kml_tree_helpers import KML, KML_NS, find_style_selector, style_url_id
from GIS.scripts.text_normalization import normalize_block

FIELD_CAPTURE_DIR = Path(__file__).resolve().parent
GIS_DIR = FIELD_CAPTURE_DIR.parent
REPO_ROOT = GIS_DIR.parent

SENSOR_CSV = GIS_DIR / "IHV Sensors.csv"
KMZ_DOC = FIELD_CAPTURE_DIR / "IHV_doc.kml"
OUTPUT_JSON = FIELD_CAPTURE_DIR / "drone_schedule_inputs.json"
NON_GRAPE_SENSOR_BLOCKS = {"I"}
REFERENCE_FLIGHT_MINUTES = {"P": 21.0, "Ca": 31.0}
TIME_BUFFER_MULTIPLIER = 1.5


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
    style_ref = style_url_id(style_url) or style_url.strip().lstrip("#")
    selector_with_parent = find_style_selector(document, style_ref)
    if selector_with_parent is None:
        return {}

    selector, _parent = selector_with_parent
    if selector.tag == f"{KML}StyleMap":
        for pair in selector.findall("kml:Pair", KML_NS):
            if pair.findtext("kml:key", default="", namespaces=KML_NS) != "normal":
                continue
            normal_style_url = pair.findtext("kml:styleUrl", default="", namespaces=KML_NS)
            if normal_style_url:
                return parse_style_color(document, normal_style_url)
        return {}

    if selector.tag != f"{KML}Style":
        return {}

    style = selector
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
