#!/usr/bin/env python3
"""
Compare ThingsBoard device coordinates with the canonical GIS sensor sheet.

The helper reads `dashboard/device_block_map.json` for the current dashboard-side device
locations, compares them against `GIS/IHV Sensors.csv`, and reports any missing entries or
coordinate mismatches.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from GIS.scripts.coordinate_parsing import parse_first_canonical_coordinate_pair


def compare_locations(
    by_device: dict[str, dict[str, object]],
    csv_rows: list[dict[str, str]],
) -> tuple[list[str], list[tuple[object, ...]]]:
    """Compare canonical locations by device name first and immutable dev-eui second."""

    csv_by_name: dict[str, tuple[float | None, float | None]] = {}
    csv_by_eui: dict[str, tuple[float | None, float | None]] = {}
    for row in csv_rows:
        name = row.get("Device Name", "").strip()
        dev_eui = row.get("euid", "").strip().lower()
        coordinates = parse_first_canonical_coordinate_pair(row.get("PostGIS coords", ""))
        location = coordinates if coordinates is not None else (None, None)
        if name:
            csv_by_name[name] = location
        if dev_eui:
            csv_by_eui.setdefault(dev_eui, location)

    mismatches: list[tuple[object, ...]] = []
    missing_in_csv: list[str] = []
    for dev_name, info in by_device.items():
        dev_eui = str(info.get("dev_eui") or "").strip().lower()
        csv_location = csv_by_name.get(dev_name)
        if csv_location is None and dev_eui:
            csv_location = csv_by_eui.get(dev_eui)
        if csv_location is None:
            missing_in_csv.append(dev_name)
            continue
        csv_lat, csv_lon = csv_location
        lat = _optional_float(info.get("latitude"))
        lon = _optional_float(info.get("longitude"))
        if csv_lat is None or csv_lon is None:
            if lat is not None or lon is not None:
                mismatches.append((dev_name, lat, lon, csv_lat, csv_lon, "CSV missing coords"))
            continue
        if lat is None or lon is None:
            mismatches.append(
                (dev_name, lat, lon, csv_lat, csv_lon, "Block map missing coords")
            )
        elif abs(lat - csv_lat) > 1e-6 or abs(lon - csv_lon) > 1e-6:
            mismatches.append((dev_name, lat, lon, csv_lat, csv_lon, "Mismatch"))
    return missing_in_csv, mismatches


def _optional_float(value: object) -> float | None:
    """Return numeric coordinates without accepting arbitrary object coercion."""

    return float(value) if isinstance(value, (int, float)) else None


def main() -> int:
    """Compare dashboard and CSV locations, then print a human-readable report.

    Returns:
        ``0`` after printing the comparison summary.
    """

    repo = Path(__file__).resolve().parents[1]
    block_map_path = repo / "dashboard" / "device_block_map.json"
    csv_path = repo / "GIS" / "IHV Sensors.csv"

    with open(block_map_path, "r", encoding="utf-8") as f:
        block_map = json.load(f)
    by_device = block_map["by_device_name"]

    with open(csv_path, newline="", encoding="utf-8") as f:
        csv_rows = list(csv.DictReader(f))

    missing_in_csv, mismatches = compare_locations(by_device, csv_rows)

    print("=== Missing in CSV ===")
    for dev in missing_in_csv:
        print(dev)
    print("\n=== Location mismatches ===")
    for dev, lat, lon, csv_lat, csv_lon, reason in mismatches:
        print(f"{dev}: block_map=({lat}, {lon}), csv=({csv_lat}, {csv_lon}) [{reason}]")
    if not mismatches and not missing_in_csv:
        print("All device locations match.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
