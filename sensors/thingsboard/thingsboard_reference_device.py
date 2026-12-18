"""Own reusable ThingsBoard lifecycle mechanics for named reference devices.

Domain modules provide immutable device profiles and source-specific server attributes. This
owner performs only exact lookup, idempotent creation, ID extraction, attribute writes,
device-token reads, and explicit Public-customer assignment.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError
from urllib.parse import quote

from sensors.thingsboard.thingsboard_entities import entity_id_from_value
from sensors.thingsboard.thingsboard_transport import (
    ThingsBoardSession,
    session_request,
)


@dataclass(frozen=True)
class ReferenceDeviceProfile:
    """Describe one repository-owned ThingsBoard reference device.

    Attributes:
        name: Exact tenant device name.
        label: Human-readable ThingsBoard label.
        device_type: ThingsBoard device type.
        description: Stable source and purpose description.
    """

    name: str
    label: str
    device_type: str
    description: str


def find_device(
    session: ThingsBoardSession,
    *,
    device_name: str,
) -> dict[str, Any] | None:
    """Return an exact tenant device match when one exists.

    Args:
        session: Authenticated ThingsBoard connection.
        device_name: Exact tenant device name to resolve.

    Returns:
        Object-shaped device payload, or ``None`` when the device is absent.

    Raises:
        HTTPError: If ThingsBoard returns an error other than not found.
        ValueError: If the endpoint returns a non-object payload.
    """

    try:
        payload = session_request(
            session,
            path=f"/api/tenant/devices?deviceName={quote(device_name, safe='')}",
            method="GET",
        )
    except HTTPError as error:
        if error.code == 404:
            return None
        raise
    if payload is None:
        return None
    if not isinstance(payload, dict):
        raise ValueError("ThingsBoard exact-device lookup did not return an object")
    return payload


def create_device(
    session: ThingsBoardSession,
    *,
    profile: ReferenceDeviceProfile,
) -> dict[str, Any]:
    """Create one reference device from its domain-owned profile.

    Args:
        session: Authenticated ThingsBoard connection.
        profile: Exact device identity and description.

    Returns:
        Object-shaped payload for the created device.

    Raises:
        HTTPError: If ThingsBoard rejects the create request.
        ValueError: If ThingsBoard does not return an object-shaped device.
    """

    payload = session_request(
        session,
        path="/api/device",
        method="POST",
        payload={
            "name": profile.name,
            "type": profile.device_type,
            "label": profile.label,
            "additionalInfo": {
                "gateway": False,
                "overwriteActivityTime": False,
                "description": profile.description,
            },
        },
    )
    if not isinstance(payload, dict):
        raise ValueError("ThingsBoard device creation did not return an object")
    return payload


def ensure_device(
    session: ThingsBoardSession,
    *,
    profile: ReferenceDeviceProfile,
) -> tuple[dict[str, Any], bool]:
    """Return one idempotently provisioned reference device.

    Args:
        session: Authenticated ThingsBoard connection.
        profile: Exact device identity and description.

    Returns:
        Device payload and whether this call created it.

    Raises:
        HTTPError: If ThingsBoard rejects a lookup or create request.
        ValueError: If ThingsBoard returns a malformed payload.
    """

    existing = find_device(session, device_name=profile.name)
    if existing is not None:
        return existing, False
    return create_device(session, profile=profile), True


def device_id(device: Mapping[str, Any]) -> str:
    """Extract the required ThingsBoard device ID.

    Args:
        device: ThingsBoard device payload containing a flat or nested entity ID.

    Returns:
        Non-empty device identifier.

    Raises:
        ValueError: If the payload has no usable device ID.
    """

    identifier = entity_id_from_value(device.get("id"))
    if identifier is None:
        raise ValueError("ThingsBoard reference device has no ID")
    return identifier


def require_device_id(session: ThingsBoardSession, *, device_name: str) -> str:
    """Return the ID of one exact tenant device that must already exist.

    ThingsBoard keeps device names unique in a tenant, so the exact-name lookup reads one
    device in one request instead of every device page.

    Args:
        session: Authenticated ThingsBoard connection.
        device_name: Exact tenant device name to resolve.

    Returns:
        Non-empty device identifier.

    Raises:
        HTTPError: If ThingsBoard returns an error other than not found.
        ValueError: If no device has the name, or the device has no ID.
    """

    device = find_device(session, device_name=device_name)
    if device is None:
        raise ValueError(f"ThingsBoard device {device_name!r} does not exist")
    return device_id(device)


def update_server_attributes(
    session: ThingsBoardSession,
    *,
    current_device_id: str,
    attributes: Mapping[str, Any],
) -> None:
    """Replace or add source-specific server attributes on one device.

    Args:
        session: Authenticated ThingsBoard connection.
        current_device_id: Reference device receiving the attributes.
        attributes: Domain-owned server-scope attribute values.

    Raises:
        HTTPError: If ThingsBoard rejects the attribute update.
    """

    session_request(
        session,
        path=f"/api/plugins/telemetry/DEVICE/{current_device_id}/attributes/SERVER_SCOPE",
        method="POST",
        payload=dict(attributes),
    )


def access_token(session: ThingsBoardSession, *, current_device_id: str) -> str:
    """Read one device HTTP access token without logging it.

    Args:
        session: Authenticated ThingsBoard connection.
        current_device_id: Reference device whose credentials are requested.

    Returns:
        Dedicated device access token.

    Raises:
        HTTPError: If ThingsBoard rejects the credential request.
        ValueError: If the credential response is malformed or not token-based.
    """

    credentials = session_request(
        session,
        path=f"/api/device/{current_device_id}/credentials",
        method="GET",
    )
    if not isinstance(credentials, dict):
        raise ValueError("ThingsBoard device credentials response is not an object")
    token = credentials.get("credentialsId")
    if credentials.get("credentialsType") != "ACCESS_TOKEN" or not isinstance(token, str):
        raise ValueError("ThingsBoard reference device does not use an access token")
    return token


def ensure_device_public(
    session: ThingsBoardSession,
    *,
    current_device_id: str,
) -> bool:
    """Assign one reference device to ThingsBoard's Public customer.

    Args:
        session: Authenticated ThingsBoard connection.
        current_device_id: Reference device whose public assignment is required.

    Returns:
        ``True`` when this call created the assignment, otherwise ``False``.

    Raises:
        HTTPError: If ThingsBoard rejects the read or assignment request.
        ValueError: If ThingsBoard returns a malformed device-info response.
    """

    info = session_request(
        session,
        path=f"/api/device/info/{current_device_id}",
        method="GET",
    )
    if not isinstance(info, dict):
        raise ValueError("ThingsBoard device-info response is not an object")
    if info.get("customerIsPublic") is True:
        return False
    session_request(
        session,
        path=f"/api/customer/public/device/{current_device_id}",
        method="POST",
    )
    return True


__all__ = [
    "ReferenceDeviceProfile",
    "access_token",
    "create_device",
    "device_id",
    "ensure_device",
    "ensure_device_public",
    "find_device",
    "require_device_id",
    "update_server_attributes",
]
