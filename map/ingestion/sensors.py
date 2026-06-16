"""Sensor-location loading helpers for live map catalog tables."""

from __future__ import annotations

import csv
from pathlib import Path
import re
from typing import Any

from GIS.scripts.coordinate_parsing import parse_first_canonical_coordinate_pair
from GIS.scripts.text_normalization import normalize_block, normalize_eui_hint, normalize_text

DEFAULT_SENSOR_SOURCE = "GIS/IHV Sensors.csv"


def sensor_records_from_csv(
    source: str | Path = DEFAULT_SENSOR_SOURCE,
) -> list[dict[str, Any]]:
    """Build live-catalog sensor records from the enriched GIS sensor sheet."""

    source_path = Path(source)
    records: list[dict[str, Any]] = []
    with source_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for raw_row in reader:
            record = _sensor_record(
                {key: value or "" for key, value in raw_row.items() if key},
                source_uri=str(source_path),
            )
            if record is not None:
                records.append(record)
    return records


def _sensor_record(row: dict[str, str], *, source_uri: str) -> dict[str, Any] | None:
    sensor_name = normalize_text(row.get("Device Name"))
    if not sensor_name:
        return None
    coordinates, coordinate_source = _sensor_coordinates(row)
    if coordinates is None:
        return None
    lat, lon = coordinates
    dev_eui = normalize_eui_hint(row.get("euid"))
    label = normalize_text(row.get("Label")) or None
    description = normalize_text(row.get("Description")) or None
    return {
        "sensor_id": _sensor_id(sensor_name),
        "sensor_name": sensor_name,
        "block_id": normalize_block(row.get("Block")) or None,
        "label": label,
        "description": description,
        "slope": normalize_text(row.get("Slope")) or None,
        "fix": normalize_text(row.get("Fix")) or None,
        "dev_eui": dev_eui,
        "source_uri": source_uri,
        "coordinate_source": coordinate_source,
        "latitude": lat,
        "longitude": lon,
        "geometry": {"type": "Point", "coordinates": [lon, lat]},
    }


def _sensor_coordinates(
    row: dict[str, str],
) -> tuple[tuple[float, float] | None, str | None]:
    thingsboard = parse_first_canonical_coordinate_pair(row.get("Thingsboard coords"))
    if thingsboard is not None:
        return thingsboard, "thingsboard"
    kmz = parse_first_canonical_coordinate_pair(row.get("kmz coords"))
    if kmz is not None:
        return kmz, "kmz"
    return None, None


def _sensor_id(sensor_name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", sensor_name.lower()).strip("-")
    return f"sensor:{slug or 'unnamed'}"
