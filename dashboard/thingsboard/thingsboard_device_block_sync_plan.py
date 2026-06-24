"""Pure planning helpers for syncing normalized block metadata into ThingsBoard."""

from __future__ import annotations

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
    "latitude",
    "longitude",
    "location_source",
)


def build_attribute_payload(device_record: dict[str, Any]) -> dict[str, Any]:
    """Project one mapping record into the managed SERVER_SCOPE attribute payload."""
    payload: dict[str, Any] = {}
    block = device_record.get("block")
    if block is not None:
        payload["block"] = block
    slope = device_record.get("slope")
    if slope:
        payload["slope"] = slope
    latitude = device_record.get("latitude")
    longitude = device_record.get("longitude")
    if latitude is not None and longitude is not None:
        payload["latitude"] = latitude
        payload["longitude"] = longitude
        payload["location_source"] = "GIS/IHV-2026-06-24.kmz"
    return payload


def build_device_entity_payload(
    device_entity: dict[str, Any],
    label: str | None,
) -> dict[str, Any]:
    """Clone a device entity payload while replacing its label value."""
    payload = dict(device_entity)
    payload["label"] = label or ""
    return payload


def build_attribute_delete_keys(payload: dict[str, Any]) -> list[str]:
    """List stale removed keys and omitted managed keys that should be deleted first."""
    delete_keys = list(STALE_SERVER_SCOPE_ATTRIBUTE_KEYS)
    delete_keys.extend(
        key for key in MANAGED_SERVER_SCOPE_ATTRIBUTE_KEYS if key not in payload
    )
    return delete_keys


def collect_updates(
    mapping: dict[str, Any],
    live_devices: list[dict[str, str]],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Match live devices to mapping rows and prepare the sync worklist."""
    by_device_name = mapping.get("by_device_name")
    if not isinstance(by_device_name, dict):
        raise ValueError("Mapping file is missing by_device_name")

    updates: list[dict[str, Any]] = []
    unmatched_devices: list[str] = []
    for device in sorted(live_devices, key=lambda item: item["name"]):
        mapped = by_device_name.get(device["name"])
        if not isinstance(mapped, dict):
            unmatched_devices.append(device["name"])
            continue
        attributes = build_attribute_payload(mapped)
        updates.append(
            {
                "device_id": device["id"],
                "device_name": device["name"],
                "entity_label": mapped.get("label"),
                "attributes": attributes,
                "attribute_delete_keys": build_attribute_delete_keys(attributes),
            }
        )
    return updates, unmatched_devices


__all__ = [
    "MANAGED_SERVER_SCOPE_ATTRIBUTE_KEYS",
    "STALE_SERVER_SCOPE_ATTRIBUTE_KEYS",
    "build_attribute_delete_keys",
    "build_attribute_payload",
    "build_device_entity_payload",
    "collect_updates",
]
