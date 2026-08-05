"""Pure selection and payload-shaping helpers for the device/block map export."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def resolution_priority(value: str | None) -> int:
    """Rank resolution methods from strongest to weakest match quality."""
    if value == "exact-device-name":
        return 2
    if value == "dev-eui-suffix":
        return 1
    return 0


def selection_priority(entry: dict[str, Any]) -> tuple[int, int, int, int]:
    """Build the sort key used to choose a preferred resolved device record."""
    gis_device_name = str(entry.get("gis_device_name") or "")
    device_name_value = str(entry.get("device_name") or "")
    return (
        resolution_priority(entry.get("resolution")),
        int(gis_device_name == device_name_value),
        int(entry.get("latitude") is not None and entry.get("longitude") is not None),
        -len(gis_device_name),
    )


def select_preferred_device_record(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Select the highest-priority resolved device record from competing entries."""
    if not entries:
        raise ValueError("Expected at least one entry to select preferred device record")
    return max(entries, key=selection_priority)


def serialize_resolved_entry(item: dict[str, Any]) -> dict[str, Any]:
    """Drop internal matching metadata from one resolved mapping record."""
    return {
        "dev_eui": item["dev_eui"],
        "block": item["block"],
        "label": item.get("label"),
        "slope": item.get("slope"),
        "fix": item.get("fix"),
        "description": item.get("description"),
        "application_name": item["application_name"],
        "latitude": item.get("latitude"),
        "longitude": item.get("longitude"),
        "altitude_asl_m": item.get("altitude_asl_m"),
    }


def serialize_device(item: dict[str, Any]) -> dict[str, Any]:
    """Project one resolved mapping record into the exported device-candidate shape."""
    return {
        "block": item["block"],
        "label": item.get("label"),
        "slope": item.get("slope"),
        "fix": item.get("fix"),
        "description": item["description"],
        "eui_hint": item.get("eui_hint"),
        "latitude": item.get("latitude"),
        "longitude": item.get("longitude"),
        "altitude_asl_m": item.get("altitude_asl_m"),
        "device_name": item["device_name"],
        "dev_eui": item["dev_eui"],
        "application_name": item["application_name"],
    }


def serialize_unresolved_entry(item: dict[str, Any]) -> dict[str, Any]:
    """Project one unresolved GIS row into the exported review-queue shape."""
    return {
        "device_name": item["gis_device_name"],
        "block": item["block"],
        "label": item.get("label"),
        "slope": item.get("slope"),
        "fix": item.get("fix"),
        "description": item["description"],
        "eui_hint": item.get("eui_hint"),
        "latitude": item.get("latitude"),
        "longitude": item.get("longitude"),
        "altitude_asl_m": item.get("altitude_asl_m"),
    }


def build_by_device_name(
    resolved_entries: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Index resolved mapping records by ThingsBoard device name."""
    by_device_name_candidates: dict[str, list[dict[str, Any]]] = {}
    for item in resolved_entries:
        by_device_name_candidates.setdefault(item["device_name"], []).append(item)
    return {
        device_name_value: serialize_resolved_entry(select_preferred_device_record(entries))
        for device_name_value, entries in by_device_name_candidates.items()
    }


def build_by_dev_eui(resolved_entries: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Index resolved mapping records by ThingsBoard DevEUI."""
    by_dev_eui_candidates: dict[str, list[dict[str, Any]]] = {}
    for item in resolved_entries:
        by_dev_eui_candidates.setdefault(item["dev_eui"], []).append(item)

    by_dev_eui: dict[str, dict[str, Any]] = {}
    for dev_eui, entries in by_dev_eui_candidates.items():
        selected = select_preferred_device_record(entries)
        by_dev_eui[dev_eui] = {
            "device_name": selected["device_name"],
            "block": selected["block"],
            "label": selected.get("label"),
            "slope": selected.get("slope"),
            "fix": selected.get("fix"),
            "description": selected.get("description"),
            "application_name": selected["application_name"],
            "latitude": selected.get("latitude"),
            "longitude": selected.get("longitude"),
            "altitude_asl_m": selected.get("altitude_asl_m"),
        }
    return by_dev_eui


def build_by_block(resolved_entries: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Group resolved mapping records by vineyard block for dashboard planning."""
    by_block: dict[str, list[dict[str, Any]]] = {}
    for item in resolved_entries:
        current_block = item["block"] or "UNASSIGNED"
        device_summary: dict[str, Any] = {
            "device_name": item["device_name"],
            "dev_eui": item["dev_eui"],
            "label": item.get("label"),
            "slope": item.get("slope"),
            "fix": item.get("fix"),
            "description": item.get("description"),
            "latitude": item.get("latitude"),
            "longitude": item.get("longitude"),
            "altitude_asl_m": item.get("altitude_asl_m"),
        }
        by_block.setdefault(current_block, []).append(device_summary)

    for devices in by_block.values():
        devices.sort(key=lambda item: item["device_name"])
    return by_block


def build_mapping_payload(
    *,
    repo_root: Path,
    csv_path: Path,
    config_path: Path,
    live_devices: list[dict[str, str]],
    resolved_entries: list[dict[str, Any]],
    unresolved_entries: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build the exported device/block mapping payload from normalized row data."""
    sorted_resolved_entries = sorted(resolved_entries, key=lambda item: item["device_name"])
    sorted_unresolved_entries = sorted(
        unresolved_entries,
        key=lambda item: item["gis_device_name"],
    )
    by_device_name = build_by_device_name(sorted_resolved_entries)
    by_dev_eui = build_by_dev_eui(sorted_resolved_entries)
    by_block = build_by_block(sorted_resolved_entries)

    return {
        "sources": {
            "gis_csv": str(csv_path.relative_to(repo_root)),
            "thingsboard_config": str(config_path.relative_to(repo_root)),
            "canonical_postgis": "postgresql://gis.map_catalog_sensors",
        },
        "summary": {
            "live_device_count": len(live_devices),
            "resolved_count": len(sorted_resolved_entries),
            "unresolved_count": len(sorted_unresolved_entries),
            "block_count": len(by_block),
        },
        "by_device_name": by_device_name,
        "by_dev_eui": by_dev_eui,
        "by_block": by_block,
        "devices": [serialize_device(item) for item in sorted_resolved_entries],
        "unresolved": [serialize_unresolved_entry(item) for item in sorted_unresolved_entries],
    }


__all__ = [
    "build_by_block",
    "build_by_dev_eui",
    "build_by_device_name",
    "build_mapping_payload",
    "resolution_priority",
    "selection_priority",
    "select_preferred_device_record",
    "serialize_device",
    "serialize_resolved_entry",
    "serialize_unresolved_entry",
]
