#!/usr/bin/env python3
"""Preview and run normalized vineyard block synchronization for ThingsBoard.

The command owns live identity projection, target admission, mapping, and private planned
previews. The execution adapter owns typed update records and authenticated mutation order.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from common.io.json_helpers import load_json_object
from dataclasses import dataclass
from typing import Any

from sensors.inventory.sensor_inventory_policy import is_ignored_sensor_identity
from sensors.thingsboard.thingsboard_entities import (
    entity_id_from_item as _entity_id_from_item,
)
from sensors.thingsboard.thingsboard_device_block_sync_execution import (
    DeviceBlockUpdate,
    apply_device_block_updates,
)
from sensors.thingsboard.thingsboard_device_queries import (
    DeviceSnapshot,
    load_device_snapshot,
    device_name as _device_name,
    fetch_device_attributes as _fetch_device_attributes,
)
from sensors.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MAPPING_PATH = REPO_ROOT / "sensors/data/device_block_map.json"
DEFAULT_CONFIG_PATH = REPO_ROOT / THINGSBOARD_CREDENTIALS_PATH


# Delete stale pre-canonical block/coordinate keys until a live fleet sweep confirms they no
# longer exist on any device. Only then can this cleanup path be removed.
_STALE_SERVER_SCOPE_ATTRIBUTE_KEYS = (
    "block_kind",
    "block_resolution",
    "block_source",
    "gis_device_name",
    "label",
    "lat",
    "lon",
)
_MANAGED_SERVER_SCOPE_ATTRIBUTE_KEYS = (
    "block",
    "slope",
    "fix",
    "latitude",
    "longitude",
    "location_source",
    "altitude_asl_m",
    "altitude_vertical_datum",
)


_IDENTITY_ATTRIBUTE_KEYS = ("dev_eui",)


def _collect_live_device_identities(snapshot: DeviceSnapshot) -> list[dict[str, str]]:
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


def _select_devices_by_name(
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


def _build_attribute_payload(device_record: dict[str, Any]) -> dict[str, Any]:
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


def _build_attribute_delete_keys(payload: dict[str, Any]) -> list[str]:
    """List attribute keys that must be deleted before a managed write.

    Args:
        payload: Managed attributes that will remain after the update.

    Returns:
        Stale predecessor keys followed by managed keys omitted from ``payload``.
    """
    delete_keys: list[str] = list(_STALE_SERVER_SCOPE_ATTRIBUTE_KEYS)
    delete_keys.extend(
        key for key in _MANAGED_SERVER_SCOPE_ATTRIBUTE_KEYS if key not in payload
    )
    return delete_keys


@dataclass(frozen=True)
class _SyncPlan:
    """Bind typed updates and unmatched names to their ordered operator preview.

    Attributes:
        updates: GIS-backed updates in device-name order.
        unmatched_devices: Sorted live names absent from both mapping indexes.
    """

    updates: list[DeviceBlockUpdate]
    unmatched_devices: list[str]

    @classmethod
    def from_mapping(
        cls,
        mapping: dict[str, Any],
        live_devices: list[dict[str, str]],
    ) -> _SyncPlan:
        """Match live devices to GIS mapping rows and build the typed sync worklist.

        Args:
            mapping: Checked-in device block map containing name and dev-eui indexes.
            live_devices: Selected tenant devices with canonical ``id`` and ``name`` fields.

        Returns:
            A plan with typed updates and unmatched live names.

        Raises:
            ValueError: If either required mapping index is not an object.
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
            attributes = _build_attribute_payload(mapped)
            updates.append(
                DeviceBlockUpdate(
                    device_id=device["id"],
                    device_name=device["name"],
                    entity_label=mapped.get("label"),
                    entity_description=mapped.get("description"),
                    attributes=attributes,
                    attribute_delete_keys=tuple(_build_attribute_delete_keys(attributes)),
                )
            )
        return cls(updates, unmatched_devices)

    def render(self) -> list[str]:
        """Render a stable line-oriented preview of one device-block sync plan.

        Returns:
            Human-readable preview lines, including cleanup keys and unmatched devices when
            present.
        """

        lines = [
            f"Matched devices: {len(self.updates)}",
            f"Unmatched live devices: {len(self.unmatched_devices)}",
        ]
        if self.updates and self.updates[0].attribute_delete_keys:
            lines.append(
                "SERVER_SCOPE keys to delete before write: "
                + ", ".join(str(key) for key in self.updates[0].attribute_delete_keys)
            )
        lines.extend(_render_update(update) for update in self.updates)
        if self.unmatched_devices:
            lines.append("Unmatched live devices:")
            lines.extend(f"- {name}" for name in self.unmatched_devices)
        return lines


def _render_update(update: DeviceBlockUpdate) -> str:
    """Render one typed update with only its present optional metadata."""

    attrs = update.attributes
    details: list[str] = []
    if update.entity_label:
        details.append(f"entity_label={update.entity_label!r}")
    if update.entity_description:
        details.append(f"entity_description={update.entity_description!r}")
    if attrs.get("slope"):
        details.append(f"slope={attrs['slope']!r}")
    if attrs.get("fix"):
        details.append(f"fix={attrs['fix']!r}")
    if attrs.get("latitude") is not None and attrs.get("longitude") is not None:
        details.append(f"latitude={attrs['latitude']!r}")
        details.append(f"longitude={attrs['longitude']!r}")
    if attrs.get("altitude_asl_m") is not None:
        details.append(f"altitude_asl_m={attrs['altitude_asl_m']!r}")
    suffix = "" if not details else ", " + ", ".join(details)
    return f"- {update.device_name}: block={attrs.get('block')!r}{suffix}"


def main() -> int:
    """Parse arguments, preview the sync plan, and optionally apply it to ThingsBoard.

    Returns:
        Zero after a preview or successful apply, or one when inventory discovery, planning, or
        an API request fails.
    """
    parser = argparse.ArgumentParser()
    parser.add_argument("--mapping", type=Path, default=DEFAULT_MAPPING_PATH)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    parser.add_argument("--page-size", type=int, default=100)
    parser.add_argument(
        "--device-name",
        action="append",
        default=[],
        help="Limit the preview or write to one live device name; repeat as needed.",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write attributes into ThingsBoard. Without this flag, only print the plan.",
    )
    args = parser.parse_args()

    try:
        mapping = load_json_object(args.mapping)
        snapshot = load_device_snapshot(args.config, args.page_size)
        session = snapshot.session
        live_devices = _collect_live_device_identities(snapshot)
        live_devices = _select_devices_by_name(live_devices, args.device_name)
        plan = _SyncPlan.from_mapping(
            mapping,
            live_devices,
        )
    except (OSError, ValueError) as exc:
        print(f"ThingsBoard block sync failed: {exc}", file=sys.stderr)
        return 1

    print("\n".join(plan.render()))
    if not args.apply:
        print("Dry run only. Re-run with --apply to write SERVER_SCOPE attributes.")
        return 0

    try:
        apply_device_block_updates(session, plan.updates)
    except (OSError, ValueError) as exc:
        print(f"ThingsBoard block sync write failed: {exc}", file=sys.stderr)
        return 1

    print("Applied SERVER_SCOPE block attributes successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
