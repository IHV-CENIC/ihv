#!/usr/bin/env python3
"""Enrich the GIS sensor sheet with workbook IDs and coordinate provenance.

This CLI composes inventory, ThingsBoard, normalized KMZ point, and vineyard-block owners into
the maintained CSV. KMZ archive parsing stays in ``enrich_sensor_sheet_kmz_points`` while this
module retains row-level enrichment and file orchestration.
"""

from __future__ import annotations

import argparse
import csv
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError


from GIS.kmz.kml_text_helpers import clean_fix_value
from GIS.scripts.coordinate_parsing import format_coordinate_pair
from GIS.scripts.enrich_sensor_sheet_blocks import (
    infer_block_from_coords,
    load_block_geometry,
    nearest_block_for_field,
)
from GIS.scripts.enrich_sensor_sheet_inventory import (
    inventory_base_name,
    load_inventory_records,
)
from GIS.scripts.enrich_sensor_sheet_inventory_matching import merge_rows_with_inventory
from GIS.scripts.enrich_sensor_sheet_kmz import (
    expand_se0x_sensor_rows,
    format_kmz_points,
    match_kmz_points,
    se0x_parent_primary_point,
    select_fix_quality,
)
from GIS.scripts.enrich_sensor_sheet_kmz_points import load_kmz_points
from GIS.scripts.text_normalization import normalize_text
from dashboard.thingsboard.thingsboard_device_attribute_records import (
    load_device_attribute_records,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CSV = REPO_ROOT / "GIS" / "IHV Sensors.csv"
DEFAULT_INVENTORY = REPO_ROOT / "GIS" / "IHV-LoRaWAN devices.xlsx"
DEFAULT_KMZ = REPO_ROOT / "GIS" / "IHV-2026-06-24.kmz"
DEFAULT_BLOCK_DIR = REPO_ROOT / "GIS" / "BLOCKS"
COORDINATE_HEADERS = [
    "IDB Device Name",
    "euid",
    "Thingsboard coords",
    "kmz coords",
    "Nearest block (thingsboard)",
    "Nearest block (kmz)",
]
THINGSBOARD_ATTRIBUTE_KEYS = (
    "dev_eui",
    "device_name",
    "latitude",
    "longitude",
)


def parse_float(value: Any) -> float | None:
    """Convert one scalar-like value to ``float`` when it is valid.

    Args:
        value: Integer, float, string, or arbitrary attribute value to normalize.

    Returns:
        The numeric value, or ``None`` when conversion is not possible.
    """
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return None
    return None


def extract_thingsboard_coordinates(attributes: dict[str, Any]) -> str:
    """Format canonical ThingsBoard latitude and longitude attributes.

    Args:
        attributes: Device attributes returned by the shared ThingsBoard inventory loader.

    Returns:
        A canonical coordinate pair, or an empty string when either value is unavailable.
    """
    lat = parse_float(attributes.get("latitude"))
    lon = parse_float(attributes.get("longitude"))
    if lat is None or lon is None:
        return ""
    return format_coordinate_pair(lat=lat, lon=lon)


def load_thingsboard_devices(
    config_path: Path,
    page_size: int,
) -> tuple[dict[str, dict[str, str]], dict[str, dict[str, str]]]:
    """Load live ThingsBoard devices indexed by name and normalized dev-eui.

    Args:
        config_path: ThingsBoard credential/configuration file passed to the inventory owner.
        page_size: Device page size used by the inventory request.

    Returns:
        Device records indexed first by display name and then by lowercase dev-eui.
    """
    devices_by_name: dict[str, dict[str, str]] = {}
    devices_by_dev_eui: dict[str, dict[str, str]] = {}
    for record in load_device_attribute_records(
        config_path,
        page_size,
        attribute_keys=THINGSBOARD_ATTRIBUTE_KEYS,
    ):
        current_name = record["device_name"]
        attributes = record["attributes"]
        dev_eui = normalize_text(attributes.get("dev_eui")).lower()
        if not current_name:
            continue
        device_record = {
            "device_name": current_name,
            "dev_eui": dev_eui,
            "thingsboard_coords": extract_thingsboard_coordinates(attributes),
        }
        devices_by_name[current_name] = device_record
        if dev_eui:
            devices_by_dev_eui[dev_eui] = device_record
    return devices_by_name, devices_by_dev_eui


def ensure_fieldnames(fieldnames: list[str]) -> list[str]:
    """Return the sensor-sheet headers with enrichment-owned columns present.

    Args:
        fieldnames: Input CSV header order.

    Returns:
        A copied header list preserving unmanaged columns while adding fix and coordinate
        fields.
    """
    updated = list(fieldnames)
    if "Fix" not in updated:
        insert_after = "Slope" if "Slope" in updated else "Description"
        if insert_after in updated:
            updated.insert(updated.index(insert_after) + 1, "Fix")
        else:
            updated.append("Fix")
    for header in COORDINATE_HEADERS:
        if header not in updated:
            updated.append(header)
    return updated


def enrich_row(
    row: dict[str, str],
    *,
    thingsboard_by_name: dict[str, dict[str, str]],
    thingsboard_by_dev_eui: dict[str, dict[str, str]],
    kmz_placemarks: list[dict[str, Any]],
    block_polygons: dict[str, list[list[tuple[float, float]]]],
    block_bounds: dict[str, list[tuple[float, float, float, float]]],
) -> dict[str, str]:
    """Enrich one sensor-sheet row from inventory, ThingsBoard, KMZ, and block evidence.

    Args:
        row: Merged sensor-sheet row to refresh.
        thingsboard_by_name: Live device records keyed by display name.
        thingsboard_by_dev_eui: Live device records keyed by lowercase dev-eui.
        kmz_placemarks: Normalized point records loaded from the current KMZ source.
        block_polygons: Vineyard polygons keyed by normalized block name.
        block_bounds: Bounding boxes paired with ``block_polygons`` for nearest-block lookup.

    Returns:
        A copied row with coordinate provenance, fix quality, and inferred block values
        updated.
    """
    inventory_name = normalize_text(row.get("IDB Device Name"))
    base_name = inventory_base_name(inventory_name)
    dev_eui = normalize_text(row.get("euid")).lower()

    thingsboard_entry = thingsboard_by_dev_eui.get(dev_eui) if dev_eui else None
    if thingsboard_entry is None:
        for candidate in (inventory_name, base_name, normalize_text(row.get("Device Name"))):
            if candidate and candidate in thingsboard_by_name:
                thingsboard_entry = thingsboard_by_name[candidate]
                break

    matched_kmz_points = match_kmz_points(row, placemarks=kmz_placemarks)
    matched_kmz_points = se0x_parent_primary_point(
        matched_kmz_points,
        device_name=normalize_text(row.get("Device Name")),
    )
    kmz_points = matched_kmz_points

    enriched = dict(row)
    enriched["IDB Device Name"] = inventory_name
    enriched["euid"] = dev_eui
    enriched["Thingsboard coords"] = ""
    if isinstance(thingsboard_entry, dict):
        enriched["Thingsboard coords"] = thingsboard_entry.get("thingsboard_coords", "")
    existing_fix = clean_fix_value(enriched.get("Fix"))
    enriched["Fix"] = existing_fix or select_fix_quality(
        matched_kmz_points,
        preferred_name=normalize_text(row.get("Device Name")),
    )
    enriched["kmz coords"] = format_kmz_points(
        kmz_points,
        canonical_name=inventory_name or base_name,
        gis_device_name=normalize_text(row.get("Device Name")),
    )
    if "Nearest block (thingsboard)" in enriched:
        enriched["Nearest block (thingsboard)"] = nearest_block_for_field(
            enriched,
            field="Thingsboard coords",
            block_polygons=block_polygons,
            block_bounds=block_bounds,
        )
    if "Nearest block (kmz)" in enriched:
        enriched["Nearest block (kmz)"] = nearest_block_for_field(
            enriched,
            field="kmz coords",
            block_polygons=block_polygons,
            block_bounds=block_bounds,
        )
    inferred_block = infer_block_from_coords(
        enriched,
        block_polygons=block_polygons,
        block_bounds=block_bounds,
    )
    if inferred_block:
        enriched["Block"] = inferred_block
    return enriched


def enrich_sheet(
    *,
    csv_path: Path,
    inventory_path: Path,
    thingsboard_config_path: Path,
    kmz_path: Path,
    page_size: int,
    output_path: Path,
) -> None:
    """Read source records, enrich the sensor sheet, and write the refreshed CSV.

    Args:
        csv_path: Input sensor-sheet CSV.
        inventory_path: Authoritative workbook for device IDs and dev-euis.
        thingsboard_config_path: Configuration for live ThingsBoard attribute reads.
        kmz_path: Current KMZ source of point coordinate evidence.
        page_size: Device page size for ThingsBoard inventory loading.
        output_path: Destination CSV written with enriched rows.
    """
    inventory_records = load_inventory_records(inventory_path)
    thingsboard_by_name, thingsboard_by_dev_eui = load_thingsboard_devices(
        thingsboard_config_path,
        page_size,
    )
    kmz_placemarks = load_kmz_points(kmz_path)
    block_polygons, block_bounds = load_block_geometry(DEFAULT_BLOCK_DIR)

    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"CSV file {csv_path} has no header row")
        fieldnames = ensure_fieldnames(list(reader.fieldnames))
        allowed_fields = set(fieldnames)

        raw_rows = [
            {
                key: value or ""
                for key, value in raw_row.items()
                if key and key in allowed_fields
            }
            for raw_row in reader
        ]

    merged_rows = merge_rows_with_inventory(
        rows=raw_rows,
        fieldnames=fieldnames,
        inventory_records=inventory_records,
    )
    merged_rows = expand_se0x_sensor_rows(merged_rows, placemarks=kmz_placemarks)
    enriched_rows = [
        enrich_row(
            row,
            thingsboard_by_name=thingsboard_by_name,
            thingsboard_by_dev_eui=thingsboard_by_dev_eui,
            kmz_placemarks=kmz_placemarks,
            block_polygons=block_polygons,
            block_bounds=block_bounds,
        )
        for row in merged_rows
    ]

    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(enriched_rows)


def main() -> int:
    """Run the sensor-sheet enrichment CLI and return a process-style exit code.

    Returns:
        ``0`` after writing the enriched CSV, or ``1`` after reporting a source or parse error.
    """
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--inventory", type=Path, default=DEFAULT_INVENTORY)
    parser.add_argument(
        "--config",
        type=Path,
        default=REPO_ROOT / "dashboard" / "thingsboard-credentials.secret.yaml",
    )
    parser.add_argument("--kmz", type=Path, default=DEFAULT_KMZ)
    parser.add_argument("--page-size", type=int, default=100)
    parser.add_argument("--output", type=Path, default=DEFAULT_CSV)
    args = parser.parse_args()

    try:
        enrich_sheet(
            csv_path=args.csv,
            inventory_path=args.inventory,
            thingsboard_config_path=args.config,
            kmz_path=args.kmz,
            page_size=args.page_size,
            output_path=args.output,
        )
    except (
        HTTPError,
        URLError,
        OSError,
        ValueError,
        zipfile.BadZipFile,
        ET.ParseError,
    ) as exc:
        print(f"Sensor sheet enrichment failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
