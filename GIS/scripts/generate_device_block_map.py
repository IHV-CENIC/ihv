#!/usr/bin/env python3
"""Generate a normalized device/block mapping artifact for dashboard planning."""

from __future__ import annotations

import csv
from argparse import Namespace
from pathlib import Path
from typing import Any

# Import shared helpers first (before local imports that use them)
from GIS.scripts.coordinate_parsing import parse_first_canonical_coordinate_pair
from GIS.scripts.device_block_map_payload import build_mapping_payload
from GIS.scripts.enrich_sensor_sheet_rows import parse_float
from GIS.scripts.sensor_inventory_policy import is_ignored_sensor_identity
from GIS.scripts.sensor_sheet_command import (
    REPO_ROOT,
    build_sensor_sheet_command as _build_sensor_sheet_command,
)
from GIS.scripts import text_normalization
from scripts.json_helpers import write_json
from dashboard.thingsboard.thingsboard_device_attribute_records import (
    load_device_attribute_records,
)

DEFAULT_OUTPUT = REPO_ROOT / "dashboard" / "device_block_map.json"
DEVICE_BLOCK_ATTRIBUTE_KEYS = ("dev_eui", "application_name", "device_name")
ALTITUDE_ASL_HEADER = "Altitude ASL (m, NAVD88)"


def load_live_devices(config_path: Path, page_size: int) -> list[dict[str, str]]:
    """Load the live ThingsBoard devices plus the attributes used for GIS matching."""
    devices: list[dict[str, str]] = []
    for record in load_device_attribute_records(
        config_path,
        page_size,
        attribute_keys=DEVICE_BLOCK_ATTRIBUTE_KEYS,
    ):
        current_name = record["device_name"]
        attributes = record["attributes"]
        dev_eui = text_normalization.normalize_text(attributes.get("dev_eui")).lower()
        if not current_name or not dev_eui:
            continue
        if is_ignored_sensor_identity(device_name=current_name, dev_eui=dev_eui):
            continue
        devices.append(
            {
                "device_name": current_name,
                "dev_eui": dev_eui,
                "application_name": text_normalization.normalize_text(
                    attributes.get("application_name")
                ),
            }
        )
    return sorted(devices, key=lambda item: item["device_name"])


def resolve_entry(
    row: dict[str, str],
    *,
    devices_by_name: dict[str, dict[str, str]],
    devices_by_dev_eui: dict[str, dict[str, str]],
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Resolve one GIS CSV row against the live ThingsBoard device inventory."""
    gis_device_name = text_normalization.normalize_text(row.get("Device Name"))
    description = text_normalization.normalize_text(row.get("Description"))
    block = text_normalization.normalize_block(row.get("Block"))
    label = text_normalization.normalize_text(row.get("Label")) or None
    slope = text_normalization.normalize_optional_text(row.get("Slope"))
    fix = text_normalization.normalize_optional_text(row.get("Fix"))
    altitude_asl_m = parse_float(row.get(ALTITUDE_ASL_HEADER))
    eui_hint = text_normalization.normalize_eui_hint(row.get("euid"))
    canonical_coordinates = parse_first_canonical_coordinate_pair(row.get("PostGIS coords"))
    if not gis_device_name or is_ignored_sensor_identity(
        device_name=gis_device_name,
        dev_eui=eui_hint,
    ):
        return None, None

    matched_device: dict[str, str] | None = None
    resolution = "unresolved"
    if gis_device_name in devices_by_name:
        matched_device = devices_by_name[gis_device_name]
        resolution = "exact-device-name"
    elif eui_hint:
        candidates = [
            device
            for dev_eui, device in devices_by_dev_eui.items()
            if dev_eui.endswith(eui_hint)
        ]
        if len(candidates) == 1:
            matched_device = candidates[0]
            resolution = "dev-eui-suffix"

    base_entry: dict[str, Any] = {
        "gis_device_name": gis_device_name,
        "block": block,
        "label": label,
        "slope": slope,
        "fix": fix,
        "description": description,
        "eui_hint": eui_hint,
        "latitude": canonical_coordinates[0] if canonical_coordinates is not None else None,
        "longitude": canonical_coordinates[1] if canonical_coordinates is not None else None,
        "altitude_asl_m": altitude_asl_m,
    }
    if matched_device is None:
        return None, base_entry

    resolved = {
        **base_entry,
        "device_name": matched_device["device_name"],
        "dev_eui": matched_device["dev_eui"],
        "application_name": matched_device["application_name"] or None,
        "resolution": resolution,
    }
    return resolved, None


def collect_mapping(
    *,
    csv_path: Path,
    config_path: Path,
    page_size: int,
) -> dict[str, Any]:
    """Build the full device/block mapping payload from GIS and live device data."""
    live_devices = load_live_devices(config_path, page_size)
    devices_by_name = {item["device_name"]: item for item in live_devices}
    devices_by_dev_eui = {item["dev_eui"]: item for item in live_devices}

    resolved_entries: list[dict[str, Any]] = []
    unresolved_entries: list[dict[str, Any]] = []
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for raw_row in reader:
            row = {key: value or "" for key, value in raw_row.items() if key}
            resolved, unresolved = resolve_entry(
                row,
                devices_by_name=devices_by_name,
                devices_by_dev_eui=devices_by_dev_eui,
            )
            if resolved is not None:
                resolved_entries.append(resolved)
            elif unresolved is not None:
                unresolved_entries.append(unresolved)

    return build_mapping_payload(
        repo_root=REPO_ROOT,
        csv_path=csv_path,
        config_path=config_path,
        live_devices=live_devices,
        resolved_entries=resolved_entries,
        unresolved_entries=unresolved_entries,
    )


def _generate_device_block_map_command(args: Namespace) -> None:
    """Collect and persist the device/block map from shared parsed arguments.

    Args:
        args: Shared sensor-sheet, ThingsBoard, page-size, and output arguments.
    """

    payload = collect_mapping(
        csv_path=args.csv,
        config_path=args.config,
        page_size=args.page_size,
    )
    write_json(args.output, payload)


main = _build_sensor_sheet_command(
    _generate_device_block_map_command,
    default_output=DEFAULT_OUTPUT,
    failure_label="Device/block mapping generation",
)


if __name__ == "__main__":
    raise SystemExit(main())
