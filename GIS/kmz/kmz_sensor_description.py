"""Sensor-row lookup and description formatting helpers for KMZ normalization."""

from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Any

from GIS.scripts.se0x_names import normalize_kmz_name
from GIS.scripts.text_normalization import clean_fix_value

from GIS.kmz.kml_text_helpers import (
    description_lines,
    extract_description_euid,
    extract_fix_quality,
)
from common.values.text_values import collapsed_text as _collapsed_text

SLOPE_RE = re.compile(r"^(upslope|downslope|flat)$", re.IGNORECASE)


def extract_description_slope(value: Any) -> str:
    """Extract the slope label embedded in a placemark description."""
    for line in description_lines(value):
        if SLOPE_RE.fullmatch(line) is not None:
            return line.lower()
    return ""


def load_sensor_rows(path: Path) -> dict[str, dict[str, str]]:
    """Load sensor-sheet rows keyed by normalized device name."""
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows: dict[str, dict[str, str]] = {}
        for row in reader:
            device_name = normalize_kmz_name(_collapsed_text(row.get("Device Name")))
            if device_name:
                rows[device_name.upper()] = row
        return rows


def resolve_block_field(sensor_row: dict[str, str]) -> str:
    """Resolve the block field directly from the maintained sensor-sheet column."""
    return _collapsed_text(sensor_row.get("Block"))


def resolve_label_field(name: str, sensor_row: dict[str, str]) -> str:
    """Resolve the label field to embed for a normalized device placemark."""
    normalized_name = normalize_kmz_name(name)
    sensor_number_match = re.fullmatch(r"(SE0X-LS-\d+)\s+Sensor\s+([1-4])", normalized_name)
    base_label = _collapsed_text(sensor_row.get("Label"))
    if sensor_number_match is not None:
        sensor_number = sensor_number_match.group(2)
        if base_label:
            if re.search(rf"\bSensor\s+{sensor_number}$", base_label):
                return base_label
            return f"{base_label} Sensor {sensor_number}"
        return f"{sensor_number_match.group(1)} Sensor {sensor_number}"
    if base_label:
        return base_label
    return normalized_name


def description_fields(
    *,
    name: str,
    raw_description: str,
    sensor_row: dict[str, str] | None,
) -> dict[str, str]:
    """Build the normalized description fields for one placemark."""
    row = sensor_row or {}
    normalized_name = normalize_kmz_name(name)
    return {
        "Device Name": normalized_name,
        "Block": resolve_block_field(row),
        "Label": resolve_label_field(normalized_name, row),
        "Slope": _collapsed_text(row.get("Slope"))
        or extract_description_slope(raw_description),
        "Fix Quality": clean_fix_value(row.get("Fix")) or extract_fix_quality(raw_description),
        "EUID": _collapsed_text(row.get("euid")).lower()
        or extract_description_euid(raw_description),
    }


def render_description(fields: dict[str, str]) -> str:
    """Render placemark description fields in the canonical multiline order."""
    ordered = [
        "Device Name",
        "Block",
        "Label",
        "Slope",
        "Fix Quality",
        "EUID",
    ]
    return "\n".join(f"{label}: {fields.get(label, '')}" for label in ordered)
