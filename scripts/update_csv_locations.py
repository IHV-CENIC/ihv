#!/usr/bin/env python3
"""
Update GIS/IHV Sensors.csv with canonical locations and nearest blocks.

The script rewrites only the `kmz coords` and `Nearest block (kmz)` columns from
`dashboard/device_block_map.json`, leaving the rest of the sheet untouched.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
import sys
from typing import Any

REPO = Path(__file__).resolve().parents[1]
if __package__ in {None, ""}:
    sys.path.insert(0, str(REPO))

from scripts.coordinate_parsing import format_coordinate_pair

MAP_PATH = REPO / "dashboard" / "device_block_map.json"
CSV_PATH = REPO / "GIS" / "IHV Sensors.csv"
TMP_PATH = REPO / "GIS" / "IHV Sensors.csv.tmp"


def load_block_map(map_path: Path = MAP_PATH) -> dict[str, dict[str, Any]]:
    """Load the dashboard device map keyed by device name.

    Args:
        map_path: Path to the JSON file containing the dashboard-derived device map.

    Returns:
        The nested ``by_device_name`` mapping from the JSON payload.
    """

    with open(map_path, "r", encoding="utf-8") as handle:
        payload = json.load(handle)
    return payload["by_device_name"]


def load_csv_rows(csv_path: Path = CSV_PATH) -> tuple[list[dict[str, str]], list[str]]:
    """Load the sensor sheet rows and preserve the CSV header order.

    Args:
        csv_path: Path to the canonical GIS sensor CSV.

    Returns:
        A tuple of ``(rows, fieldnames)`` ready for in-memory updates.
    """

    with open(csv_path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        fieldnames = list(reader.fieldnames or [])
    return rows, fieldnames


def apply_canonical_locations(
    rows: list[dict[str, str]],
    block_map: dict[str, dict[str, Any]],
) -> None:
    """Update in-memory CSV rows with canonical coordinates and nearest-block values.

    Args:
        rows: Parsed rows from the GIS sensor sheet.
        block_map: Device metadata keyed by ThingsBoard device name.
    """

    for row in rows:
        device_name = row["Device Name"].strip()
        if device_name not in block_map:
            continue

        info = block_map[device_name]
        latitude = info.get("latitude")
        longitude = info.get("longitude")
        block = info.get("block")
        if latitude is not None and longitude is not None:
            row["kmz coords"] = format_coordinate_pair(
                lat=float(latitude),
                lon=float(longitude),
            )
        if block:
            row["Nearest block (kmz)"] = str(block)


def write_updated_csv(
    rows: list[dict[str, str]],
    fieldnames: list[str],
    tmp_path: Path = TMP_PATH,
) -> None:
    """Write the updated rows to the temporary CSV path.

    Args:
        rows: Updated sensor rows to serialize.
        fieldnames: Original CSV header order.
        tmp_path: Temporary file used before replacing the original CSV.
    """

    with open(tmp_path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def replace_csv(csv_path: Path = CSV_PATH, tmp_path: Path = TMP_PATH) -> None:
    """Atomically replace the canonical CSV with the updated temporary file.

    Args:
        csv_path: Existing CSV path to replace.
        tmp_path: Temporary CSV written by :func:`write_updated_csv`.
    """

    csv_path.unlink()
    tmp_path.rename(csv_path)


def main() -> int:
    """Apply canonical device coordinates to the GIS sensor sheet.

    Returns:
        ``0`` after the CSV has been rewritten successfully.
    """

    block_map = load_block_map()
    rows, fieldnames = load_csv_rows()
    apply_canonical_locations(rows, block_map)
    write_updated_csv(rows, fieldnames)
    replace_csv()
    print("IHV Sensors.csv updated with canonical locations and nearest blocks.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
