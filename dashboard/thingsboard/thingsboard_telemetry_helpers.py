"""Helpers for reading ThingsBoard telemetry-key inventory exports."""

from __future__ import annotations

from typing import Any


def telemetry_devices(telemetry_inventory: dict[str, Any]) -> list[dict[str, Any]]:
    """Return object-shaped device records from a ThingsBoard telemetry inventory.

    Args:
        telemetry_inventory: Export produced by the ThingsBoard telemetry-key inventory.

    Returns:
        Device records in inventory order. Malformed non-object entries are skipped.

    Raises:
        ValueError: If the inventory does not contain a list-shaped ``devices`` field.
    """
    devices = telemetry_inventory.get("devices")
    if not isinstance(devices, list):
        raise ValueError("Telemetry inventory devices are missing")
    return [device for device in devices if isinstance(device, dict)]


def telemetry_device_names_by_id(
    telemetry_inventory: dict[str, Any],
) -> dict[str, str]:
    """Build a device-id to device-name lookup from a telemetry inventory.

    Args:
        telemetry_inventory: Export produced by the ThingsBoard telemetry-key inventory.

    Returns:
        Device names keyed by device ID.
    """
    result: dict[str, str] = {}
    for device in telemetry_devices(telemetry_inventory):
        device_id = device.get("id")
        device_name = device.get("name")
        if isinstance(device_id, str) and isinstance(device_name, str):
            result[device_id] = device_name
    return result


def telemetry_devices_by_name(
    telemetry_inventory: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """Build a device-name to telemetry-device lookup from a telemetry inventory.

    Args:
        telemetry_inventory: Export produced by the ThingsBoard telemetry-key inventory.

    Returns:
        Object-shaped telemetry device records keyed by non-empty device name.
    """
    result: dict[str, dict[str, Any]] = {}
    for device in telemetry_devices(telemetry_inventory):
        device_name = device.get("name")
        if isinstance(device_name, str) and device_name:
            result[device_name] = device
    return result


def telemetry_key_names(device: dict[str, Any]) -> set[str] | None:
    """Return normalized timeseries key names from one telemetry-device record.

    Args:
        device: Device record from a ThingsBoard telemetry-key inventory.

    Returns:
        Non-empty string keys as a set, or ``None`` when ``timeseries_keys`` is not
        list-shaped.
    """
    timeseries_keys = device.get("timeseries_keys")
    if not isinstance(timeseries_keys, list):
        return None
    return {key for key in timeseries_keys if isinstance(key, str) and key}
