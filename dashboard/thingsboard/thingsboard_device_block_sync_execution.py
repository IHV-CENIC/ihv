"""Apply typed device-block plans through one authenticated ThingsBoard session.

This module owns the ordered ``SERVER_SCOPE`` cleanup/write sequence and device entity-metadata
mutation. Target selection, GIS projection, CLI parsing, and preview presentation remain in
their planning and command owners.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from urllib.parse import quote

from dashboard.thingsboard.thingsboard_transport import (
    ThingsBoardSession,
    session_request as _session_request,
)
from dashboard.thingsboard.thingsboard_device_block_sync_plan import DeviceBlockUpdate


def _delete_attributes(
    session: ThingsBoardSession,
    update: DeviceBlockUpdate,
) -> None:
    """Delete stale and omitted managed attributes for one planned update.

    Args:
        session: Authenticated tenant session used for the request.
        update: Typed update whose delete keys must run before its attribute write.
    """
    if not update.attribute_delete_keys:
        return
    encoded_keys = quote(",".join(update.attribute_delete_keys), safe=",")
    _session_request(
        session,
        path=(
            f"/api/plugins/telemetry/DEVICE/{update.device_id}"
            f"/SERVER_SCOPE?keys={encoded_keys}"
        ),
        method="DELETE",
    )


def _write_attributes(
    session: ThingsBoardSession,
    update: DeviceBlockUpdate,
) -> None:
    """Write the present managed attributes for one planned update.

    Args:
        session: Authenticated tenant session used for the request.
        update: Typed update containing the ``SERVER_SCOPE`` payload. An empty payload performs
            no request after cleanup.
    """
    if not update.attributes:
        return
    _session_request(
        session,
        path=(f"/api/plugins/telemetry/DEVICE/{update.device_id}/attributes/SERVER_SCOPE"),
        method="POST",
        payload=update.attributes,
    )


def _fetch_device_entity(
    session: ThingsBoardSession,
    device_id: str,
) -> dict[str, Any]:
    """Fetch the entity payload required for a conditional label update.

    Args:
        session: Authenticated tenant session used for the request.
        device_id: ThingsBoard device identifier to retrieve.

    Returns:
        Object-shaped entity payload accepted by the device update endpoint.

    Raises:
        ValueError: If ThingsBoard returns a non-object device payload.
    """
    payload = _session_request(
        session,
        path=f"/api/device/{device_id}",
        method="GET",
    )
    if not isinstance(payload, dict):
        raise ValueError(f"ThingsBoard device payload for {device_id} was not an object")
    return payload


def _write_device_entity_metadata(
    session: ThingsBoardSession,
    update: DeviceBlockUpdate,
) -> None:
    """Write a device entity only when its planned label or description differs.

    Args:
        session: Authenticated tenant session used for the read and conditional write.
        update: Typed update containing the target device and desired label.

    Raises:
        ValueError: If ThingsBoard returns a non-object device payload.
    """
    device_entity = _fetch_device_entity(session, update.device_id)
    desired_label = update.entity_label or ""
    desired_description = update.entity_description or ""
    current_additional_info = device_entity.get("additionalInfo")
    if not isinstance(current_additional_info, dict):
        current_additional_info = {}
    if (
        device_entity.get("label") == desired_label
        and current_additional_info.get("description") == desired_description
    ):
        return
    payload = dict(device_entity)
    payload["label"] = desired_label
    payload["additionalInfo"] = {
        **current_additional_info,
        "description": desired_description,
    }
    _session_request(
        session,
        path="/api/device",
        method="POST",
        payload=payload,
    )


def apply_device_block_updates(
    session: ThingsBoardSession,
    updates: Sequence[DeviceBlockUpdate],
) -> None:
    """Apply planned device-block mutations in their required order.

    For each device, stale and omitted attributes are deleted before present managed values are
    written. The device entity is then read and updated only when its label differs.

    Args:
        session: Authenticated tenant session shared by every request.
        updates: Typed updates in the operator-reviewed plan order.

    Raises:
        ValueError: If a device entity read returns a non-object payload.
    """
    for update in updates:
        _delete_attributes(session, update)
        _write_attributes(session, update)
        _write_device_entity_metadata(session, update)


__all__ = ["apply_device_block_updates"]
