"""Project a ThingsBoard device snapshot into device-block sync identities."""

from __future__ import annotations

from GIS.scripts.sensor_inventory_policy import is_ignored_sensor_identity
from dashboard.thingsboard.thingsboard_entities import (
    entity_id_from_item as _entity_id_from_item,
)
from dashboard.thingsboard.thingsboard_device_queries import (
    DeviceSnapshot,
    device_name as _device_name,
    fetch_device_attributes as _fetch_device_attributes,
)


_IDENTITY_ATTRIBUTE_KEYS = ("dev_eui",)


def collect_live_device_identities(snapshot: DeviceSnapshot) -> list[dict[str, str]]:
    """Build the eligible live-device identities consumed by block sync planning.

    Args:
        snapshot: Authenticated session and tenant device-info payloads.

    Returns:
        Eligible device IDs, names, and normalized DevEUIs in tenant snapshot order. Device
        records without IDs and identities excluded by shared sensor policy are omitted.

    Raises:
        ValueError: If a device attribute response is malformed.
    """

    live_devices: list[dict[str, str]] = []
    for info in snapshot.device_infos:
        current_device_id = _entity_id_from_item(info)
        current_device_name = _device_name(info)
        if not current_device_id or not current_device_name:
            continue
        attributes = _fetch_device_attributes(
            snapshot.session,
            current_device_id=current_device_id,
            keys=_IDENTITY_ATTRIBUTE_KEYS,
        )
        identity = {
            "id": current_device_id,
            "name": current_device_name,
            "dev_eui": str(attributes.get("dev_eui") or "").lower(),
        }
        if not is_ignored_sensor_identity(
            device_name=identity["name"],
            dev_eui=identity["dev_eui"],
        ):
            live_devices.append(identity)
    return live_devices


__all__ = ["collect_live_device_identities"]
