"""Load live ThingsBoard devices for inventory, GIS, and sync workflows.

This direct runtime owner authenticates to ThingsBoard, pages through device records, and
retrieves device attributes or telemetry-key inventories. ``DeviceInventorySession`` keeps the
existing authenticated ``ThingsBoardSession`` with the fetched snapshot, so every endpoint uses
the same typed request owner. The
``thingsboard_telemetry_keys`` command retains argument parsing and terminal presentation;
device-block and GIS workflows import this module instead of routing through that CLI.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypedDict
from urllib.parse import urlencode

from GIS.scripts.text_normalization import normalize_text
from dashboard.thingsboard.thingsboard_api import api_request as _api_request
from dashboard.thingsboard.thingsboard_api import (
    ThingsBoardSession,
    entity_id_from_value as _entity_id_from_value,
)
from dashboard.thingsboard.thingsboard_api import (
    load_authenticated_session as _load_authenticated_session,
)


@dataclass(frozen=True)
class DeviceInventorySession:
    """Hold the authenticated session and its tenant device-info snapshot.

    Attributes:
        session: Authenticated ThingsBoard connection used for all inventory requests.
        device_infos: Tenant device-info payloads fetched from ThingsBoard.
    """

    session: ThingsBoardSession
    device_infos: list[dict[str, Any]]


class DeviceAttributeRecord(TypedDict):
    """Represent one live device and the requested server-scope attributes.

    Attributes:
        device_id: ThingsBoard device identifier.
        device_name: Normalized display name selected from attributes or device info.
        attributes: Requested server-scope attribute values keyed by attribute name.
    """

    device_id: str
    device_name: str
    attributes: dict[str, Any]


def fetch_device_infos(
    session: ThingsBoardSession,
    *,
    page_size: int,
) -> list[dict[str, Any]]:
    """Fetch every ThingsBoard device-info page for the current tenant.

    Args:
        session: Authenticated ThingsBoard connection for every page request.
        page_size: Number of device records requested per page.

    Returns:
        Device-info payloads in ThingsBoard page order.

    Raises:
        ValueError: If ThingsBoard returns a malformed device-info page.
    """

    page = 0
    devices: list[dict[str, Any]] = []
    while True:
        query = urlencode({"pageSize": page_size, "page": page})
        payload = _api_request(
            base_url=session.base_url,
            path=f"/api/tenant/deviceInfos?{query}",
            method="GET",
            headers=session.headers,
            ssl_context=session.ssl_context,
        )
        if not isinstance(payload, dict):
            raise ValueError("ThingsBoard device info list did not return a page payload")
        page_data = payload.get("data")
        if not isinstance(page_data, list):
            raise ValueError("ThingsBoard device info list payload is missing data")
        devices.extend(page_data)
        if not payload.get("hasNext"):
            return devices
        page += 1


def fetch_timeseries_keys(
    session: ThingsBoardSession,
    *,
    device_id: str,
) -> list[str]:
    """Fetch the sorted telemetry keys exposed by one ThingsBoard device.

    Args:
        session: Authenticated ThingsBoard connection for the request.
        device_id: ThingsBoard device identifier.

    Returns:
        Distinct string telemetry keys in sorted order.

    Raises:
        ValueError: If ThingsBoard does not return a list of telemetry keys.
    """

    payload = _api_request(
        base_url=session.base_url,
        path=f"/api/plugins/telemetry/DEVICE/{device_id}/keys/timeseries",
        method="GET",
        headers=session.headers,
        ssl_context=session.ssl_context,
    )
    if not isinstance(payload, list):
        raise ValueError(
            f"ThingsBoard timeseries key list for device {device_id} did not return a list"
        )
    return sorted(key for key in payload if isinstance(key, str))


def fetch_device_attributes(
    session: ThingsBoardSession,
    *,
    current_device_id: str,
    keys: Sequence[str],
) -> dict[str, Any]:
    """Fetch selected server-scope attributes for one device entity.

    Args:
        session: Authenticated ThingsBoard connection for the request.
        current_device_id: ThingsBoard device identifier.
        keys: Server-scope attribute names to request.

    Returns:
        Requested attributes indexed by their returned key.

    Raises:
        ValueError: If ThingsBoard does not return an attribute list.
    """

    payload = _api_request(
        base_url=session.base_url,
        path=(
            f"/api/plugins/telemetry/DEVICE/{current_device_id}"
            f"/values/attributes?keys={','.join(keys)}"
        ),
        method="GET",
        headers=session.headers,
        ssl_context=session.ssl_context,
    )
    if not isinstance(payload, list):
        raise ValueError(
            "ThingsBoard attribute values for device "
            f"{current_device_id} did not return a list"
        )

    attributes: dict[str, Any] = {}
    for item in payload:
        if not isinstance(item, dict):
            continue
        key = item.get("key")
        if isinstance(key, str):
            attributes[key] = item.get("value")
    return attributes


def device_id(device_info: dict[str, Any]) -> str | None:
    """Extract the device identifier from a ThingsBoard device-info payload.

    Args:
        device_info: Device-info response item from ThingsBoard.

    Returns:
        Device identifier, or ``None`` when the response lacks a usable ID.
    """

    return _entity_id_from_value(device_info.get("id"))


def device_name(device_info: dict[str, Any]) -> str:
    """Extract the display name from a ThingsBoard device-info payload.

    Args:
        device_info: Device-info response item from ThingsBoard.

    Returns:
        Device name, or ``unknown-device`` when ThingsBoard omits it.
    """

    name = device_info.get("name")
    return name if isinstance(name, str) else "unknown-device"


def load_device_inventory_session(
    config_path: Path,
    page_size: int,
) -> DeviceInventorySession:
    """Authenticate once and retrieve the tenant's device-info snapshot.

    Args:
        config_path: Path to the ThingsBoard credentials configuration.
        page_size: Number of device records requested from each page.

    Returns:
        Authenticated session and all fetched device-info payloads.
    """

    session = _load_authenticated_session(config_path)
    device_infos = fetch_device_infos(session, page_size=page_size)
    return DeviceInventorySession(session=session, device_infos=device_infos)


def load_device_attribute_records(
    config_path: Path,
    page_size: int,
    *,
    attribute_keys: Sequence[str],
) -> list[DeviceAttributeRecord]:
    """Load live devices with caller-selected server-scope attributes.

    Attribute-provided ``device_name`` values take precedence over the device-info name so
    GIS and block-sync consumers use the same normalized identity.

    Args:
        config_path: Path to the ThingsBoard credentials configuration.
        page_size: Number of device records requested from each page.
        attribute_keys: Server-scope attribute names to retrieve for every device.

    Returns:
        Attribute records for device-info rows with usable identifiers and names.
    """

    inventory_session = load_device_inventory_session(config_path, page_size)
    records: list[DeviceAttributeRecord] = []
    for info in inventory_session.device_infos:
        current_device_id = device_id(info)
        if not current_device_id:
            continue
        attributes = fetch_device_attributes(
            inventory_session.session,
            current_device_id=current_device_id,
            keys=attribute_keys,
        )
        current_name = normalize_text(attributes.get("device_name")) or normalize_text(
            device_name(info)
        )
        if current_name:
            records.append(
                {
                    "device_id": current_device_id,
                    "device_name": current_name,
                    "attributes": attributes,
                }
            )
    return records


def collect_telemetry_inventory(config_path: Path, page_size: int) -> dict[str, Any]:
    """Collect the tenant's devices and their live telemetry-key inventory.

    Args:
        config_path: Path to the ThingsBoard credentials configuration.
        page_size: Number of device records requested from each page.

    Returns:
        Redacted inventory payload with device metadata and globally observed telemetry keys.
    """

    inventory_session = load_device_inventory_session(config_path, page_size)
    inventory_devices: list[dict[str, Any]] = []
    global_keys: set[str] = set()
    for info in inventory_session.device_infos:
        current_id = device_id(info)
        if not current_id:
            continue
        keys = fetch_timeseries_keys(
            inventory_session.session,
            device_id=current_id,
        )
        global_keys.update(keys)
        inventory_devices.append(
            {
                "name": device_name(info),
                "type": info.get("type"),
                "id": current_id,
                "timeseries_keys": keys,
            }
        )
    return {
        "base_url": inventory_session.session.base_url,
        "auth_mode": inventory_session.session.auth_mode,
        "has_refresh_token": inventory_session.session.has_refresh_token,
        "device_count": len(inventory_devices),
        "global_timeseries_keys": sorted(global_keys),
        "devices": inventory_devices,
    }


__all__ = [
    "DeviceAttributeRecord",
    "DeviceInventorySession",
    "collect_telemetry_inventory",
    "device_id",
    "device_name",
    "fetch_device_attributes",
    "fetch_device_infos",
    "fetch_timeseries_keys",
    "load_device_attribute_records",
    "load_device_inventory_session",
]
