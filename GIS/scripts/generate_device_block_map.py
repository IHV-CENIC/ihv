"""Generate complete device/block mapping artifacts for dashboard planning.

Own row resolution, preferred-record selection, shared resolved-field projection
and export indexes. Authenticated queries, text, coordinates and command parsing retain their
independent owners."""

from __future__ import annotations
import csv
from argparse import Namespace
from pathlib import Path
from typing import Any
from GIS.scripts.coordinate_parsing import parse_first_canonical_coordinate_pair
from GIS.scripts.enrich_sensor_sheet_rows import parse_float
from GIS.scripts.sensor_inventory_policy import is_ignored_sensor_identity
from GIS.scripts.sensor_sheet_command import (
    REPO_ROOT,
    build_sensor_sheet_command as _build_sensor_sheet_command,
)
from GIS.scripts import text_normalization
from common.io.json_helpers import write_json
from common.values.text_values import collapsed_text as _collapsed_text
from sensors.thingsboard.thingsboard_entities import entity_id_from_item
from sensors.thingsboard.thingsboard_device_queries import (
    device_name,
    fetch_device_attributes,
    load_device_snapshot,
)


DEFAULT_OUTPUT = REPO_ROOT / "sensors/data/device_block_map.json"


DEVICE_BLOCK_ATTRIBUTE_KEYS = ("dev_eui", "application_name", "device_name")


ALTITUDE_ASL_HEADER = "Altitude ASL (m, NAVD88)"


def _load_live_devices(config_path: Path, page_size: int) -> list[dict[str, str]]:
    """Project one authenticated snapshot into the sorted GIS matching inventory.

    Attribute names take precedence over device-info names. Skip missing IDs, empty
    names or EUIs, and excluded identities. Keep source query order and duplicate
    records so complete mapping retains its existing last-record precedence.

    Args:
        config_path: ThingsBoard credentials configuration.
        page_size: Device-info pagination size.

    Returns:
        Normalized names, EUIs, and applications ordered by display name.
    """
    snapshot = load_device_snapshot(config_path, page_size)
    devices: list[dict[str, str]] = []
    for info in snapshot.device_infos:
        current_device_id = entity_id_from_item(info)
        if not current_device_id:
            continue
        attributes = fetch_device_attributes(
            snapshot.session,
            current_device_id=current_device_id,
            keys=DEVICE_BLOCK_ATTRIBUTE_KEYS,
        )
        current_name = _collapsed_text(attributes.get("device_name")) or _collapsed_text(
            device_name(info)
        )
        if not current_name:
            continue
        dev_eui = _collapsed_text(attributes.get("dev_eui")).lower()
        if not dev_eui:
            continue
        if is_ignored_sensor_identity(device_name=current_name, dev_eui=dev_eui):
            continue
        devices.append(
            {
                "device_name": current_name,
                "dev_eui": dev_eui,
                "application_name": _collapsed_text(attributes.get("application_name")),
            }
        )
    return sorted(devices, key=lambda item: item["device_name"])


def _resolve_entry(
    row: dict[str, str],
    *,
    devices_by_name: dict[str, dict[str, str]],
    devices_by_dev_eui: dict[str, dict[str, str]],
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Resolve one GIS CSV row against the live ThingsBoard device inventory."""
    gis_device_name = _collapsed_text(row.get("Device Name"))
    description = _collapsed_text(row.get("Description"))
    block = text_normalization.normalize_optional_text(row.get("Block"))
    label = _collapsed_text(row.get("Label")) or None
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
    """Collect the complete mapping from the GIS sheet and live device inventory.

    Args:
        csv_path: Source GIS sensor sheet beneath the repository root.
        config_path: ThingsBoard credentials path beneath the repository root.
        page_size: Live inventory query page size.

    Returns:
        Complete mapping indexes, candidates, unresolved rows, and source counts.

    Raises:
        OSError: If source files or live device requests fail.
        ValueError: If source paths are outside the repository root or input is invalid.
    """
    live_devices = _load_live_devices(config_path, page_size)
    devices_by_name = {item["device_name"]: item for item in live_devices}
    devices_by_dev_eui = {item["dev_eui"]: item for item in live_devices}

    resolved_entries: list[dict[str, Any]] = []
    unresolved_entries: list[dict[str, Any]] = []
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for raw_row in reader:
            row = {key: value or "" for key, value in raw_row.items() if key}
            resolved, unresolved = _resolve_entry(
                row,
                devices_by_name=devices_by_name,
                devices_by_dev_eui=devices_by_dev_eui,
            )
            if resolved is not None:
                resolved_entries.append(resolved)
            elif unresolved is not None:
                unresolved_entries.append(unresolved)

    return _build_mapping_payload(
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


def _resolution_priority(value: str | None) -> int:
    """Rank resolution methods from strongest to weakest match quality."""
    if value == "exact-device-name":
        return 2
    if value == "dev-eui-suffix":
        return 1
    return 0


def _selection_priority(entry: dict[str, Any]) -> tuple[int, int, int, int]:
    """Build the precedence tuple consumed by max for preferred records.

    Args:
        entry: Resolved GIS row with matching evidence and optional coordinates.

    Returns:
        Higher resolution rank first, then exact GIS/device-name agreement,
        available coordinates, and shorter GIS names. Index builders retain the
        first supplied entry when all four values tie.
    """
    gis_device_name = str(entry.get("gis_device_name") or "")
    device_name_value = str(entry.get("device_name") or "")
    return (
        _resolution_priority(entry.get("resolution")),
        int(gis_device_name == device_name_value),
        int(entry.get("latitude") is not None and entry.get("longitude") is not None),
        -len(gis_device_name),
    )


def _resolved_entry_details(item: dict[str, Any]) -> dict[str, Any]:
    """Return the common ordered fields used by both resolved indexes.

    Args:
        item: Resolved row with required block and application-name fields.

    Returns:
        Shared labels, deployment metadata, and canonical coordinates.

    Raises:
        KeyError: If a required block or application-name field is missing.
    """
    return {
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


def _serialize_resolved_entry(item: dict[str, Any]) -> dict[str, Any]:
    """Drop internal matching metadata from one resolved mapping record."""
    return {"dev_eui": item["dev_eui"], **_resolved_entry_details(item)}


def _serialize_device(item: dict[str, Any]) -> dict[str, Any]:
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


def _serialize_unresolved_entry(item: dict[str, Any]) -> dict[str, Any]:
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


def _build_by_device_name(
    resolved_entries: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Index records by device name, retaining the first supplied entry on tied priority.

    Args:
        resolved_entries: Resolved records in supplied order.

    Returns:
        Each name mapped to its highest-priority record projection.
    """
    by_device_name_candidates: dict[str, list[dict[str, Any]]] = {}
    for item in resolved_entries:
        by_device_name_candidates.setdefault(item["device_name"], []).append(item)
    return {
        device_name_value: _serialize_resolved_entry(max(entries, key=_selection_priority))
        for device_name_value, entries in by_device_name_candidates.items()
    }


def _build_by_dev_eui(resolved_entries: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Index records by EUI, retaining the first supplied entry on tied priority.

    Args:
        resolved_entries: Resolved records in supplied order.

    Returns:
        Each EUI mapped to its highest-priority record projection.
    """
    by_dev_eui_candidates: dict[str, list[dict[str, Any]]] = {}
    for item in resolved_entries:
        by_dev_eui_candidates.setdefault(item["dev_eui"], []).append(item)

    by_dev_eui: dict[str, dict[str, Any]] = {}
    for dev_eui, entries in by_dev_eui_candidates.items():
        selected = max(entries, key=_selection_priority)
        by_dev_eui[dev_eui] = {
            "device_name": selected["device_name"],
            **_resolved_entry_details(selected),
        }
    return by_dev_eui


def _build_by_block(resolved_entries: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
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


def _build_mapping_payload(
    *,
    repo_root: Path,
    csv_path: Path,
    config_path: Path,
    live_devices: list[dict[str, str]],
    resolved_entries: list[dict[str, Any]],
    unresolved_entries: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build the exported map from resolved and unresolved source rows.

    Args:
        repo_root: Root used for relative source paths.
        csv_path: GIS sheet source path.
        config_path: Live device configuration source path.
        live_devices: Complete filtered live inventory used for summary counts.
        resolved_entries: Matched records in source order before stable sorting.
        unresolved_entries: Unmatched rows retained for review.

    Returns:
        Source metadata, counts, indexes, device candidates, and unresolved rows.

    Raises:
        ValueError: If a source path is outside repo_root.
        KeyError: If a normalized record lacks a required export field.
    """
    sorted_resolved_entries = sorted(resolved_entries, key=lambda item: item["device_name"])
    sorted_unresolved_entries = sorted(
        unresolved_entries,
        key=lambda item: item["gis_device_name"],
    )
    by_device_name = _build_by_device_name(sorted_resolved_entries)
    by_dev_eui = _build_by_dev_eui(sorted_resolved_entries)
    by_block = _build_by_block(sorted_resolved_entries)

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
        "devices": [_serialize_device(item) for item in sorted_resolved_entries],
        "unresolved": [
            _serialize_unresolved_entry(item) for item in sorted_unresolved_entries
        ],
    }


__all__ = ["collect_mapping", "main"]


if __name__ == "__main__":
    raise SystemExit(main())
