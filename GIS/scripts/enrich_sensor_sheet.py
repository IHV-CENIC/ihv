#!/usr/bin/env python3
"""Compose GIS sensor-sheet source loading, enrichment policy, and CSV writes.

This package command loads inventory, ThingsBoard, KMZ, and vineyard-block evidence before
delegating pure row policy to ``enrich_sensor_sheet_rows`` and writing the maintained CSV.
"""

from __future__ import annotations

import argparse
import csv
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from urllib.error import HTTPError, URLError


from GIS.scripts import enrich_sensor_sheet_rows
from GIS.scripts.enrich_sensor_sheet_blocks import load_block_geometry
from GIS.scripts.enrich_sensor_sheet_inventory import load_inventory_records
from GIS.scripts.enrich_sensor_sheet_inventory_matching import merge_rows_with_inventory
from GIS.scripts.enrich_sensor_sheet_kmz import expand_se0x_sensor_rows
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
THINGSBOARD_ATTRIBUTE_KEYS = (
    "dev_eui",
    "device_name",
    "latitude",
    "longitude",
)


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
            "thingsboard_coords": enrich_sensor_sheet_rows.extract_thingsboard_coordinates(
                attributes
            ),
        }
        devices_by_name[current_name] = device_record
        if dev_eui:
            devices_by_dev_eui[dev_eui] = device_record
    return devices_by_name, devices_by_dev_eui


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
        fieldnames = enrich_sensor_sheet_rows.ensure_fieldnames(list(reader.fieldnames))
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
        enrich_sensor_sheet_rows.enrich_row(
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
