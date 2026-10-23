"""Apply typed device-block plans through one authenticated ThingsBoard session.

This module owns typed update records, the ordered ``SERVER_SCOPE`` cleanup/write sequence,
and conditional entity metadata updates. The complete command owns target admission, GIS
projection, and private planned previews.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

from sensors.thingsboard.thingsboard_transport import (
    ThingsBoardSession,
    session_object_request as _session_object_request,
    session_request as _session_request,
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
    device_entity = _session_object_request(
        session,
        path=f"/api/device/{update.device_id}",
        method="GET",
        error_message=f"ThingsBoard device payload for {update.device_id} was not an object",
    )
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
    written. The device entity is then read and updated only when its label or description
    differs.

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


__all__ = ["DeviceBlockUpdate", "apply_device_block_updates"]
