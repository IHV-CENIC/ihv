#!/usr/bin/env python3
"""
Update GIS/IHV Sensors.csv with canonical locations and nearest blocks from device_block_map.json.
- Updates 'kmz coords' to match device_block_map.json lat/lon.
- Updates 'Nearest block (kmz)' to match device_block_map.json block.
- Leaves other columns unchanged.
"""
import csv
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
MAP_PATH = REPO / "dashboard" / "device_block_map.json"
CSV_PATH = REPO / "GIS" / "IHV Sensors.csv"
TMP_PATH = REPO / "GIS" / "IHV Sensors.csv.tmp"

with open(MAP_PATH, "r", encoding="utf-8") as f:
    block_map = json.load(f)["by_device_name"]

with open(CSV_PATH, newline='', encoding="utf-8") as f:
    reader = csv.DictReader(f)
    rows = list(reader)
    fieldnames = reader.fieldnames

for row in rows:
    dev = row["Device Name"].strip()
    if dev in block_map:
        info = block_map[dev]
        lat = info.get("latitude")
        lon = info.get("longitude")
        block = info.get("block")
        if lat is not None and lon is not None:
            row["kmz coords"] = f"lat={lat}, lon={lon}"
        if block:
            row["Nearest block (kmz)"] = str(block)

with open(TMP_PATH, "w", newline='', encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)

# Replace original file
Path(CSV_PATH).unlink()
Path(TMP_PATH).rename(CSV_PATH)

print("IHV Sensors.csv updated with canonical locations and nearest blocks.")
