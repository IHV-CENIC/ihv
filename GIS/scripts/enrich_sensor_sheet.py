#!/usr/bin/env python3
"""Compose GIS sensor-sheet source loading, enrichment policy, and CSV writes.

This package command loads inventory, ThingsBoard, and canonical PostGIS evidence before
delegating pure row policy to ``enrich_sensor_sheet_rows`` and writing the maintained CSV.
"""

from __future__ import annotations

import csv
from pathlib import Path


from GIS.scripts import enrich_sensor_sheet_rows
from GIS.scripts.enrich_sensor_sheet_inventory import load_inventory_records
from GIS.scripts.enrich_sensor_sheet_inventory_rows import merge_rows_with_inventory
from GIS.scripts.enrich_sensor_sheet_postgis import (
    load_postgis_reference,
    merge_rows_with_postgis,
)
from GIS.scripts.enrich_sensor_sheet_reference import SensorSheetEnrichmentReference
from GIS.scripts.sensor_inventory_policy import is_ignored_sensor_identity
from GIS.scripts.sensor_sheet_command import (
    DEFAULT_SENSOR_CSV,
    REPO_ROOT,
    build_sensor_sheet_command as _build_sensor_sheet_command,
)
from dashboard.thingsboard.thingsboard_entities import entity_id_from_item
from dashboard.thingsboard.thingsboard_device_queries import (
    device_name,
    fetch_device_attributes,
    load_device_snapshot,
)
from dashboard.thingsboard.thingsboard_telemetry_snapshot_reads import (
    fetch_latest_timeseries_values,
)
from scripts.text_values import collapsed_text as _collapsed_text

DEFAULT_INVENTORY = REPO_ROOT / "GIS" / "IHV-LoRaWAN devices.xlsx"
THINGSBOARD_ATTRIBUTE_KEYS = (
    "dev_eui",
    "device_name",
    "latitude",
    "longitude",
)
FIRMWARE_TELEMETRY_KEYS = (
    "data_FIRMWARE_VERSION",
    "data_firmware_version",
    "firmwareVersion",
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
    snapshot = load_device_snapshot(config_path, page_size)
    for info in snapshot.device_infos:
        current_id = entity_id_from_item(info)
        if current_id is None:
            continue
        attributes = fetch_device_attributes(
            snapshot.session,
            current_device_id=current_id,
            keys=THINGSBOARD_ATTRIBUTE_KEYS,
        )
        current_name = _collapsed_text(attributes.get("device_name")) or _collapsed_text(
            device_name(info)
        )
        dev_eui = _collapsed_text(attributes.get("dev_eui")).lower()
        if not current_name:
            continue
        if is_ignored_sensor_identity(device_name=current_name, dev_eui=dev_eui):
            continue
        latest = fetch_latest_timeseries_values(
            snapshot.session,
            device_id=current_id,
            keys=FIRMWARE_TELEMETRY_KEYS,
        )
        firmware_version = next(
            (
                _collapsed_text(latest.get(key))
                for key in FIRMWARE_TELEMETRY_KEYS
                if _collapsed_text(latest.get(key))
            ),
            "unknown",
        )
        device_record = {
            "device_name": current_name,
            "dev_eui": dev_eui,
            "thingsboard_coords": enrich_sensor_sheet_rows.extract_thingsboard_coordinates(
                attributes
            ),
            "firmware_version": firmware_version,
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
    page_size: int,
    output_path: Path,
) -> None:
    """Read source records, enrich the sensor sheet, and write the refreshed CSV.

    Args:
        csv_path: Input sensor-sheet CSV.
        inventory_path: Authoritative workbook for device IDs and dev-euis.
        thingsboard_config_path: Configuration for live ThingsBoard attribute reads.
        page_size: Device page size for ThingsBoard inventory loading.
        output_path: Destination CSV written with enriched rows.
    """
    inventory_records = load_inventory_records(inventory_path)
    thingsboard_by_name, thingsboard_by_dev_eui = load_thingsboard_devices(
        thingsboard_config_path,
        page_size,
    )
    postgis_reference = load_postgis_reference()
    enrichment_reference = SensorSheetEnrichmentReference.from_postgis(
        thingsboard_by_name=thingsboard_by_name,
        thingsboard_by_dev_eui=thingsboard_by_dev_eui,
        postgis=postgis_reference,
    )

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
            if not is_ignored_sensor_identity(
                device_name=raw_row.get("Device Name"),
                dev_eui=raw_row.get("euid"),
            )
        ]

    merged_rows = merge_rows_with_postgis(
        raw_rows,
        fieldnames=fieldnames,
        reference=postgis_reference,
    )
    merged_rows = merge_rows_with_inventory(
        rows=merged_rows,
        fieldnames=fieldnames,
        inventory_records=inventory_records,
    )
    enriched_rows = [
        enrich_sensor_sheet_rows.enrich_row(
            row,
            reference=enrichment_reference,
        )
        for row in merged_rows
    ]

    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(enriched_rows)


main = _build_sensor_sheet_command(
    lambda args: enrich_sheet(
        csv_path=args.csv,
        inventory_path=args.inventory,
        thingsboard_config_path=args.config,
        page_size=args.page_size,
        output_path=args.output,
    ),
    default_output=DEFAULT_SENSOR_CSV,
    default_inventory=DEFAULT_INVENTORY,
    failure_label="Sensor sheet enrichment",
)


if __name__ == "__main__":
    raise SystemExit(main())
