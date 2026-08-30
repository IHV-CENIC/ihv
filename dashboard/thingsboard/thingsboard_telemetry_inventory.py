"""Assemble the redacted ThingsBoard device and telemetry-key inventory report."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from dashboard.thingsboard.thingsboard_entities import entity_id_from_item
from dashboard.thingsboard.thingsboard_device_queries import (
    device_name,
    load_device_snapshot,
)
from dashboard.thingsboard.thingsboard_telemetry_snapshot_reads import fetch_timeseries_keys


def collect_telemetry_inventory(config_path: Path, page_size: int) -> dict[str, Any]:
    """Collect the tenant devices and their live telemetry-key inventory.

    Args:
        config_path: Path to the ThingsBoard credentials configuration.
        page_size: Number of device records requested from each page.

    Returns:
        Redacted inventory payload with device metadata and globally observed telemetry keys.
    """

    snapshot = load_device_snapshot(config_path, page_size)
    inventory_devices: list[dict[str, Any]] = []
    global_keys: set[str] = set()
    for info in snapshot.device_infos:
        current_id = entity_id_from_item(info)
        if not current_id:
            continue
        keys = fetch_timeseries_keys(snapshot.session, device_id=current_id)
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
        "base_url": snapshot.session.base_url,
        "auth_mode": snapshot.session.auth_mode,
        "has_refresh_token": snapshot.session.has_refresh_token,
        "device_count": len(inventory_devices),
        "global_timeseries_keys": sorted(global_keys),
        "devices": inventory_devices,
    }


__all__ = ["collect_telemetry_inventory"]
