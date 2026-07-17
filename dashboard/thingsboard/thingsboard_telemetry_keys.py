#!/usr/bin/env python3
"""Collect live ThingsBoard device telemetry keys for dashboard planning."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Sequence, TypedDict
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode

if __package__ in {None, ""}:
    from direct_script_bootstrap import bootstrap_repo_root

    bootstrap_repo_root()

from scripts.json_helpers import write_json
from GIS.scripts.text_normalization import normalize_text
from dashboard.thingsboard.thingsboard_api import api_request as _api_request
from dashboard.thingsboard.thingsboard_api import (
    entity_id_from_value as _entity_id_from_value,
)
from dashboard.thingsboard.thingsboard_api import (
    load_authenticated_session as _load_authenticated_session,
)


class DeviceInfoSession(TypedDict):
    """Authenticated ThingsBoard session data plus fetched device-info payloads."""

    base_url: str
    ssl_context: Any
    headers: dict[str, str]
    auth_mode: str
    has_refresh_token: bool
    device_infos: list[dict[str, Any]]


class DeviceAttributeRecord(TypedDict):
    """One live device plus selected server-scope attributes."""

    device_id: str
    device_name: str
    attributes: dict[str, Any]


def fetch_device_infos(
    *,
    base_url: str,
    headers: dict[str, str],
    ssl_context: Any,
    page_size: int,
) -> list[dict[str, Any]]:
    """Fetch every ThingsBoard device-info page for the current tenant."""
    page = 0
    devices: list[dict[str, Any]] = []
    while True:
        query = urlencode({"pageSize": page_size, "page": page})
        payload = _api_request(
            base_url=base_url,
            path=f"/api/tenant/deviceInfos?{query}",
            method="GET",
            headers=headers,
            ssl_context=ssl_context,
        )
        if not isinstance(payload, dict):
            raise ValueError("ThingsBoard device info list did not return a page payload")
        page_data = payload.get("data")
        if not isinstance(page_data, list):
            raise ValueError("ThingsBoard device info list payload is missing data")
        devices.extend(page_data)
        has_next = payload.get("hasNext")
        if not has_next:
            return devices
        page += 1


def fetch_timeseries_keys(
    *,
    base_url: str,
    headers: dict[str, str],
    ssl_context: Any,
    device_id: str,
) -> list[str]:
    """Fetch and sort the distinct timeseries keys exposed by one device."""
    payload = _api_request(
        base_url=base_url,
        path=f"/api/plugins/telemetry/DEVICE/{device_id}/keys/timeseries",
        method="GET",
        headers=headers,
        ssl_context=ssl_context,
    )
    if not isinstance(payload, list):
        raise ValueError(
            f"ThingsBoard timeseries key list for device {device_id} did not return a list"
        )
    return sorted(key for key in payload if isinstance(key, str))


def fetch_device_attributes(
    *,
    base_url: str,
    headers: dict[str, str],
    ssl_context: Any,
    current_device_id: str,
    keys: Sequence[str],
) -> dict[str, Any]:
    """Fetch selected server-scope attributes for one device entity."""
    payload = _api_request(
        base_url=base_url,
        path=(
            f"/api/plugins/telemetry/DEVICE/{current_device_id}"
            f"/values/attributes?keys={','.join(keys)}"
        ),
        method="GET",
        headers=headers,
        ssl_context=ssl_context,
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
        if not isinstance(key, str):
            continue
        attributes[key] = item.get("value")
    return attributes


def device_id(device_info: dict[str, Any]) -> str | None:
    """Extract the device identifier from a ThingsBoard device-info payload."""
    return _entity_id_from_value(device_info.get("id"))


def device_name(device_info: dict[str, Any]) -> str:
    """Extract the device name from a ThingsBoard device-info payload."""
    name = device_info.get("name")
    if isinstance(name, str):
        return name
    return "unknown-device"


def load_device_info_session(config_path: Path, page_size: int) -> DeviceInfoSession:
    """Authenticate once and fetch the current ThingsBoard device-info pages."""
    session = _load_authenticated_session(config_path)
    device_infos = fetch_device_infos(
        base_url=session.base_url,
        headers=session.headers,
        ssl_context=session.ssl_context,
        page_size=page_size,
    )
    return {
        "base_url": session.base_url,
        "ssl_context": session.ssl_context,
        "headers": session.headers,
        "auth_mode": session.auth_mode,
        "has_refresh_token": session.has_refresh_token,
        "device_infos": device_infos,
    }


def load_device_attribute_records(
    config_path: Path,
    page_size: int,
    *,
    attribute_keys: Sequence[str],
) -> list[DeviceAttributeRecord]:
    """Load live devices plus selected server-scope attribute keys."""
    session = load_device_info_session(config_path, page_size)
    base_url = session["base_url"]
    ssl_context = session["ssl_context"]
    headers = session["headers"]
    infos = session["device_infos"]

    records: list[DeviceAttributeRecord] = []
    for info in infos:
        current_device_id = device_id(info)
        if not current_device_id:
            continue
        attributes = fetch_device_attributes(
            base_url=base_url,
            headers=headers,
            ssl_context=ssl_context,
            current_device_id=current_device_id,
            keys=attribute_keys,
        )
        current_name = normalize_text(attributes.get("device_name")) or normalize_text(
            device_name(info)
        )
        if not current_name:
            continue
        records.append(
            {
                "device_id": current_device_id,
                "device_name": current_name,
                "attributes": attributes,
            }
        )
    return records


def collect_inventory(config_path: Path, page_size: int) -> dict[str, Any]:
    """Collect a tenant-wide inventory of devices and their live telemetry keys."""
    session = load_device_info_session(config_path, page_size)
    base_url = session["base_url"]
    ssl_context = session["ssl_context"]
    headers = session["headers"]
    auth_mode = session["auth_mode"]
    has_refresh_token = session["has_refresh_token"]
    devices = session["device_infos"]
    inventory_devices: list[dict[str, Any]] = []
    global_keys: set[str] = set()
    for info in devices:
        current_id = device_id(info)
        if not current_id:
            continue
        keys = fetch_timeseries_keys(
            base_url=base_url,
            headers=headers,
            ssl_context=ssl_context,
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
        "base_url": base_url,
        "auth_mode": auth_mode,
        "has_refresh_token": has_refresh_token,
        "device_count": len(inventory_devices),
        "global_timeseries_keys": sorted(global_keys),
        "devices": inventory_devices,
    }


def print_summary(inventory: dict[str, Any]) -> None:
    """Print a concise summary of the collected telemetry-key inventory."""
    print(f"ThingsBoard base URL: {inventory['base_url']}")
    print(f"Auth mode: {inventory['auth_mode']}")
    print(f"Device count: {inventory['device_count']}")
    print("Global keys:")
    for key in inventory.get("global_timeseries_keys", []):
        print(f"- {key}")


def main() -> int:
    """Parse CLI arguments, collect telemetry keys, and optionally write JSON output."""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        default="dashboard/thingsboard-credentials.secret.yaml",
        type=Path,
    )
    parser.add_argument("--page-size", default=100, type=int)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    try:
        inventory = collect_inventory(args.config, args.page_size)
    except (HTTPError, URLError, OSError, ValueError) as exc:
        print(f"ThingsBoard telemetry key probe failed: {exc}", file=sys.stderr)
        return 1

    print_summary(inventory)
    if args.output:
        write_json(args.output, inventory)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
