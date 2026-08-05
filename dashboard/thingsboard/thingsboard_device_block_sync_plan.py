"""Plan normalized vineyard block updates for ThingsBoard devices.

This module owns target selection and the typed worklist derived from the checked-in GIS
mapping. Authenticated reads and writes stay outside this pure planning boundary.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


# Delete stale pre-canonical block/coordinate keys until a live fleet sweep confirms they no
# longer exist on any device. Only then can this cleanup path be removed.
STALE_SERVER_SCOPE_ATTRIBUTE_KEYS = (
    "block_kind",
    "block_resolution",
    "block_source",
    "gis_device_name",
    "label",
    "lat",
    "lon",
)
MANAGED_SERVER_SCOPE_ATTRIBUTE_KEYS = (
    "block",
    "slope",
    "fix",
    "latitude",
    "longitude",
    "location_source",
    "altitude_asl_m",
    "altitude_vertical_datum",
)


@dataclass(frozen=True)
class DeviceBlockUpdate:
    """Describe the complete managed-metadata update for one ThingsBoard device.

    Attributes:
        device_id: ThingsBoard identifier for the target device.
        device_name: Tenant display name used in operator previews.
        entity_label: Desired device entity label, or ``None`` to clear it.
        entity_description: Desired device entity description, or ``None`` to clear it.
        attributes: GIS-backed ``SERVER_SCOPE`` values to write.
        attribute_delete_keys: Stale or omitted managed keys to remove before the write.
    """

    device_id: str
    device_name: str
    entity_label: str | None
    entity_description: str | None
    attributes: dict[str, Any]
    attribute_delete_keys: tuple[str, ...]


def select_devices_by_name(
    live_devices: list[dict[str, str]],
    requested_names: list[str],
) -> list[dict[str, str]]:
    """Select exact live-device targets for a preview or write.

    Args:
        live_devices: Current tenant devices with canonical IDs and display names.
        requested_names: Optional exact names supplied through repeated CLI flags.

    Returns:
        Every live device when no names are requested, otherwise requested devices in tenant
        order.

    Raises:
        ValueError: If any requested device name is absent from the tenant snapshot.
    """
    if not requested_names:
        return live_devices

    requested = set(requested_names)
    available = {device["name"] for device in live_devices}
    unknown = sorted(requested - available)
    if unknown:
        raise ValueError(
            "Requested ThingsBoard device names were not found: " + ", ".join(unknown)
        )
    return [device for device in live_devices if device["name"] in requested]


def build_attribute_payload(device_record: dict[str, Any]) -> dict[str, Any]:
    """Project one mapping record into managed ``SERVER_SCOPE`` attributes.

    Args:
        device_record: Normalized GIS mapping row for one device.

    Returns:
        Present block, slope, and paired coordinate values with their location provenance.
    """
    payload: dict[str, Any] = {}
    block = device_record.get("block")
    if block is not None:
        payload["block"] = block
    slope = device_record.get("slope")
    if slope:
        payload["slope"] = slope
    fix = device_record.get("fix")
    if fix:
        payload["fix"] = fix
    latitude = device_record.get("latitude")
    longitude = device_record.get("longitude")
    if latitude is not None and longitude is not None:
        payload["latitude"] = latitude
        payload["longitude"] = longitude
        payload["location_source"] = "postgresql://gis.map_catalog_sensors"
    altitude_asl_m = device_record.get("altitude_asl_m")
    if isinstance(altitude_asl_m, (float, int)):
        payload["altitude_asl_m"] = altitude_asl_m
        payload["altitude_vertical_datum"] = "NAVD88"
    return payload


def build_attribute_delete_keys(payload: dict[str, Any]) -> list[str]:
    """List attribute keys that must be deleted before a managed write.

    Args:
        payload: Managed attributes that will remain after the update.

    Returns:
        Stale predecessor keys followed by managed keys omitted from ``payload``.
    """
    delete_keys: list[str] = list(STALE_SERVER_SCOPE_ATTRIBUTE_KEYS)
    delete_keys.extend(
        key for key in MANAGED_SERVER_SCOPE_ATTRIBUTE_KEYS if key not in payload
    )
    return delete_keys


def collect_updates(
    mapping: dict[str, Any],
    live_devices: list[dict[str, str]],
) -> tuple[list[DeviceBlockUpdate], list[str]]:
    """Match live devices to GIS mapping rows and build the typed sync worklist.

    Args:
        mapping: Checked-in device block map containing name and dev-eui indexes.
        live_devices: Selected tenant devices with canonical ``id`` and ``name`` fields.

    Returns:
        Typed updates for mapped devices and the names of devices absent from the mapping.

    Raises:
        ValueError: If the mapping lacks an object-shaped ``by_device_name`` index.
    """
    by_device_name = mapping.get("by_device_name")
    if not isinstance(by_device_name, dict):
        raise ValueError("Mapping file is missing by_device_name")
    by_dev_eui = mapping.get("by_dev_eui")
    if not isinstance(by_dev_eui, dict):
        raise ValueError("Mapping file is missing by_dev_eui")

    updates: list[DeviceBlockUpdate] = []
    unmatched_devices: list[str] = []
    for device in sorted(live_devices, key=lambda item: item["name"]):
        mapped = by_device_name.get(device["name"])
        if not isinstance(mapped, dict) and device.get("dev_eui"):
            mapped = by_dev_eui.get(device["dev_eui"])
        if not isinstance(mapped, dict):
            unmatched_devices.append(device["name"])
            continue
        attributes = build_attribute_payload(mapped)
        updates.append(
            DeviceBlockUpdate(
                device_id=device["id"],
                device_name=device["name"],
                entity_label=mapped.get("label"),
                entity_description=mapped.get("description"),
                attributes=attributes,
                attribute_delete_keys=tuple(build_attribute_delete_keys(attributes)),
            )
        )
    return updates, unmatched_devices


__all__ = [
    "DeviceBlockUpdate",
    "MANAGED_SERVER_SCOPE_ATTRIBUTE_KEYS",
    "STALE_SERVER_SCOPE_ATTRIBUTE_KEYS",
    "build_attribute_delete_keys",
    "build_attribute_payload",
    "collect_updates",
    "select_devices_by_name",
]
