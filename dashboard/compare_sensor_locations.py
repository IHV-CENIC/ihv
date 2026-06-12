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
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from GIS.scripts.coordinate_parsing import parse_first_canonical_coordinate_pair


def parse_latlon(value: str) -> tuple[float | None, float | None]:
    """Parse a ``lat=<value>, lon=<value>`` string from the sensor sheet.

    Args:
        value: CSV cell text from the ``kmz coords`` column.

    Returns:
        A ``(latitude, longitude)`` pair, or ``(None, None)`` when the value is blank or does
        not match the expected format.
    """
    pair = parse_first_canonical_coordinate_pair(value)
    if pair is None:
        return None, None
    return pair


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

    csv_devices = {}
    with open(csv_path, newline='', encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            name = row["Device Name"].strip()
            kmz_coords = row.get("kmz coords", "").strip()
            lat, lon = parse_latlon(kmz_coords)
            if name:
                csv_devices[name] = (lat, lon)

    mismatches = []
    missing_in_csv = []
    for dev_name, info in by_device.items():
        lat = info.get("latitude")
        lon = info.get("longitude")
        if dev_name not in csv_devices:
            missing_in_csv.append(dev_name)
            continue
        csv_lat, csv_lon = csv_devices[dev_name]
        if csv_lat is None or csv_lon is None:
            mismatches.append((dev_name, lat, lon, csv_lat, csv_lon, "CSV missing coords"))
            continue
        # Allow small tolerance for float comparison
        if lat is not None and lon is not None:
            if abs(lat - csv_lat) > 1e-6 or abs(lon - csv_lon) > 1e-6:
                mismatches.append((dev_name, lat, lon, csv_lat, csv_lon, "Mismatch"))
        else:
            mismatches.append(
                (dev_name, lat, lon, csv_lat, csv_lon, "Block map missing coords")
            )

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
