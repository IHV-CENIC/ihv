#!/usr/bin/env python3
"""
Compare ThingsBoard device coordinates with the canonical GIS sensor sheet.

The helper reads `sensors/data/device_block_map.json` for the current dashboard-side device
locations, compares them against `GIS/data/IHV Sensors.csv`, and reports any missing entries or
coordinate mismatches.
"""

from __future__ import annotations

import csv
from pathlib import Path

from GIS.scripts.gis_files import SENSOR_INVENTORY_CSV
import sensors.inventory.sensor_location_comparison as _sensor_location_comparison
from common.io.json_helpers import load_json_object


def main() -> int:
    """Compare dashboard and CSV locations, then print a human-readable report.

    Returns:
        ``0`` after printing the comparison summary.
    """

    repo = Path(__file__).resolve().parents[2]
    block_map_path = repo / "sensors/data/device_block_map.json"

    block_map = load_json_object(block_map_path)
    by_device = block_map["by_device_name"]

    with open(SENSOR_INVENTORY_CSV, newline="", encoding="utf-8") as f:
        csv_rows = list(csv.DictReader(f))

    missing_in_csv, mismatches = _sensor_location_comparison.compare_locations(
        by_device,
        csv_rows,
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
