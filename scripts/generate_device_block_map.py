#!/usr/bin/env python3
"""Generate a normalized device/block mapping artifact for dashboard planning."""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError

REPO_ROOT = Path(__file__).resolve().parents[1]
if __package__ in {None, ""}:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.coordinate_parsing import parse_first_canonical_coordinate_pair
from scripts.device_block_map_payload import build_mapping_payload
from scripts.json_helpers import write_json
from scripts.text_normalization import normalize_eui_hint, normalize_text
from scripts.thingsboard_inventory import api_request
from scripts.thingsboard_telemetry_keys import (
    fetch_device_attributes as shared_fetch_device_attributes,
    load_device_attribute_records as shared_load_device_attribute_records,
)

DEFAULT_CSV = REPO_ROOT / "GIS" / "IHV Sensors.csv"
DEFAULT_OUTPUT = REPO_ROOT / "dashboard" / "device_block_map.json"


def normalize_optional_text(value: str | None) -> str | None:
    """Normalize text and treat empty or dash placeholders as missing."""
    normalized = normalize_text(value)
    if not normalized or normalized == "-":
        return None
    return normalized


def normalize_block(value: str | None) -> str | None:
    """Normalize a GIS block label while preserving missing values."""
    return normalize_optional_text(value)


def parse_canonical_coordinates(value: str | None) -> tuple[float, float] | None:
    """Parse the canonical ``lat=..., lon=...`` coordinate hint when present."""
    return parse_first_canonical_coordinate_pair(value)


def fetch_device_attributes(
    *,
    base_url: str,
    headers: dict[str, str],
    ssl_context: Any,
    current_device_id: str,
) -> dict[str, str]:
    """Fetch selected ThingsBoard attributes for one device entity."""
    attributes = shared_fetch_device_attributes(
        base_url=base_url,
        headers=headers,
        ssl_context=ssl_context,
        current_device_id=current_device_id,
        keys=("dev_eui", "application_name", "device_name"),
    )
    return {
        key: value
        for key, value in attributes.items()
        if isinstance(key, str) and isinstance(value, str)
    }


def load_live_devices(config_path: Path, page_size: int) -> list[dict[str, str]]:
    """Load the live ThingsBoard devices plus the attributes used for GIS matching."""
    devices: list[dict[str, str]] = []
    for record in shared_load_device_attribute_records(
        config_path,
        page_size,
        load_attributes=fetch_device_attributes,
    ):
        current_name = record["device_name"]
        attributes = record["attributes"]
        dev_eui = normalize_text(attributes.get("dev_eui")).lower()
        if not current_name or not dev_eui:
            continue
        devices.append(
            {
                "device_name": current_name,
                "dev_eui": dev_eui,
                "application_name": normalize_text(attributes.get("application_name")),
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
    gis_device_name = normalize_text(row.get("Device Name"))
    description = normalize_text(row.get("Description"))
    block = normalize_block(row.get("Block"))
    label = normalize_text(row.get("Label")) or None
    slope = normalize_optional_text(row.get("Slope"))
    eui_hint = normalize_eui_hint(row.get("euid"))
    canonical_coordinates = parse_canonical_coordinates(row.get("kmz coords"))
    if not gis_device_name:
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
        "description": description,
        "eui_hint": eui_hint,
        "latitude": canonical_coordinates[0] if canonical_coordinates is not None else None,
        "longitude": canonical_coordinates[1] if canonical_coordinates is not None else None,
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


def main() -> int:
    """Run the CLI mapper and return a process-style exit code."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument(
        "--config",
        type=Path,
        default=REPO_ROOT / "dashboard" / "thingsboard-credentials.secret.yaml",
    )
    parser.add_argument("--page-size", type=int, default=100)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    try:
        payload = collect_mapping(
            csv_path=args.csv,
            config_path=args.config,
            page_size=args.page_size,
        )
    except (HTTPError, URLError, OSError, ValueError) as exc:
        print(f"Device/block mapping generation failed: {exc}", file=sys.stderr)
        return 1

    write_json(args.output, payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
