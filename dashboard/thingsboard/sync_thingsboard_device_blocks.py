#!/usr/bin/env python3
"""Sync normalized vineyard block metadata through one authenticated ThingsBoard session.

This command owns GIS-backed device selection plus the ordered deletion, attribute, and
entity-label writes required to align a tenant with ``device_block_map.json``. Inventory
discovery and HTTP transport stay in their focused owners, so this module never flattens
authenticated connection details into separate request arguments.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote

from scripts.json_helpers import load_json_object
from dashboard.thingsboard.thingsboard_device_block_sync_plan import (
    build_device_entity_payload,
    collect_updates,
)
from dashboard.thingsboard.thingsboard_api import ThingsBoardSession, session_request
from dashboard.thingsboard.thingsboard_device_inventory import (
    device_id,
    device_name,
    load_device_inventory_session,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MAPPING_PATH = REPO_ROOT / "dashboard" / "device_block_map.json"
DEFAULT_CONFIG_PATH = REPO_ROOT / "dashboard" / "thingsboard-credentials.secret.yaml"


def select_devices_by_name(
    live_devices: list[dict[str, str]],
    requested_names: list[str],
) -> list[dict[str, str]]:
    """Return requested live devices, rejecting names absent from the tenant.

    Args:
        live_devices: Current tenant devices with canonical IDs and display names.
        requested_names: Optional exact names supplied through repeated CLI flags.

    Returns:
        Every live device when no names are requested, otherwise only the requested devices in
        tenant order.

    Raises:
        ValueError: If any requested device name is not present in the live tenant snapshot.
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


def write_attributes(
    *,
    session: ThingsBoardSession,
    current_device_id: str,
    payload: dict[str, Any],
) -> None:
    """Write one device's managed ``SERVER_SCOPE`` attributes when there is data to send.

    Args:
        session: Authenticated tenant session used for the write.
        current_device_id: ThingsBoard device identifier receiving the attributes.
        payload: Managed GIS-backed attributes to persist. An empty payload performs no
            request.
    """
    if not payload:
        return
    session_request(
        session,
        path=f"/api/plugins/telemetry/DEVICE/{current_device_id}/attributes/SERVER_SCOPE",
        method="POST",
        payload=payload,
    )


def fetch_device_entity(
    *,
    session: ThingsBoardSession,
    current_device_id: str,
) -> dict[str, Any]:
    """Fetch the full ThingsBoard device entity record for a label update.

    Args:
        session: Authenticated tenant session used for the read.
        current_device_id: ThingsBoard device identifier to retrieve.

    Returns:
        Object-shaped device entity accepted by the subsequent entity update.

    Raises:
        ValueError: If ThingsBoard returns a non-object device payload.
    """
    payload = session_request(
        session,
        path=f"/api/device/{current_device_id}",
        method="GET",
    )
    if not isinstance(payload, dict):
        raise ValueError(
            f"ThingsBoard device payload for {current_device_id} was not an object"
        )
    return payload


def write_device_entity_label(
    *,
    session: ThingsBoardSession,
    current_device_id: str,
    label: str | None,
) -> None:
    """Update a device's entity label only when the desired label differs.

    Args:
        session: Authenticated tenant session used for the read and conditional write.
        current_device_id: ThingsBoard device identifier to update.
        label: Desired GIS label, or ``None`` to clear the label.
    """
    device_entity = fetch_device_entity(
        session=session,
        current_device_id=current_device_id,
    )
    desired_label = label or ""
    if device_entity.get("label") == desired_label:
        return
    session_request(
        session,
        path="/api/device",
        method="POST",
        payload=build_device_entity_payload(
            device_entity,
            desired_label,
        ),
    )


def delete_attributes(
    *,
    session: ThingsBoardSession,
    current_device_id: str,
    attribute_keys: tuple[str, ...],
) -> None:
    """Delete the requested ``SERVER_SCOPE`` attribute keys from one device.

    Args:
        session: Authenticated tenant session used for the delete request.
        current_device_id: ThingsBoard device identifier containing the old attributes.
        attribute_keys: Exact managed attribute keys to remove. Empty input performs no
            request.
    """
    if not attribute_keys:
        return
    encoded_keys = quote(",".join(attribute_keys), safe=",")
    session_request(
        session,
        path=(
            f"/api/plugins/telemetry/DEVICE/{current_device_id}"
            f"/SERVER_SCOPE?keys={encoded_keys}"
        ),
        method="DELETE",
    )


def print_plan(updates: list[dict[str, Any]], unmatched_devices: list[str]) -> None:
    """Print a dry-run summary of the pending attribute and label updates.

    Args:
        updates: Matched device updates produced by the GIS-to-ThingsBoard sync plan.
        unmatched_devices: Live device names that have no entry in the checked-in mapping.
    """
    print(f"Matched devices: {len(updates)}")
    print(f"Unmatched live devices: {len(unmatched_devices)}")
    if updates:
        cleanup_keys = updates[0].get("attribute_delete_keys") or []
        if cleanup_keys:
            print(
                "SERVER_SCOPE keys to delete before write: "
                + ", ".join(str(key) for key in cleanup_keys)
            )
    for update in updates:
        attrs = update["attributes"]
        extra = ""
        if update.get("entity_label"):
            extra += f", entity_label={update['entity_label']!r}"
        if attrs.get("slope"):
            extra += f", slope={attrs['slope']!r}"
        if attrs.get("latitude") is not None and attrs.get("longitude") is not None:
            extra += f", latitude={attrs['latitude']!r}, longitude={attrs['longitude']!r}"
        print(f"- {update['device_name']}: block={attrs.get('block')!r}" + extra)
    if unmatched_devices:
        print("Unmatched live devices:")
        for name in unmatched_devices:
            print(f"- {name}")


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
        inventory_session = load_device_inventory_session(args.config, args.page_size)
        session = inventory_session.session
        live_devices = []
        for info in inventory_session.device_infos:
            current_device_id = device_id(info)
            current_device_name = device_name(info)
            if current_device_id and current_device_name:
                live_devices.append({"id": current_device_id, "name": current_device_name})
        live_devices = select_devices_by_name(live_devices, args.device_name)
        updates, unmatched_devices = collect_updates(
            mapping,
            live_devices,
        )
    except (HTTPError, URLError, OSError, ValueError) as exc:
        print(f"ThingsBoard block sync failed: {exc}", file=sys.stderr)
        return 1

    print_plan(updates, unmatched_devices)
    if not args.apply:
        print("Dry run only. Re-run with --apply to write SERVER_SCOPE attributes.")
        return 0

    try:
        for update in updates:
            delete_attributes(
                session=session,
                current_device_id=update["device_id"],
                attribute_keys=tuple(update["attribute_delete_keys"]),
            )
            write_attributes(
                session=session,
                current_device_id=update["device_id"],
                payload=update["attributes"],
            )
            write_device_entity_label(
                session=session,
                current_device_id=update["device_id"],
                label=update.get("entity_label"),
            )
    except (HTTPError, URLError, OSError, ValueError) as exc:
        print(f"ThingsBoard block sync write failed: {exc}", file=sys.stderr)
        return 1

    print("Applied SERVER_SCOPE block attributes successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
