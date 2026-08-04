"""Own the dedicated ThingsBoard device used by the PurpleAir API collector."""

from __future__ import annotations

from typing import Any
from urllib.error import HTTPError
from urllib.parse import quote

from dashboard.thingsboard.thingsboard_api import (
    ThingsBoardSession,
    entity_id_from_value,
    session_request,
)


DEVICE_NAME = "PurpleAir IHV"
DEVICE_LABEL = "PurpleAir — Iron Horse Vineyards"
DEVICE_TYPE = "air-quality"
SENSOR_INDEX = "286076"


def find_device(session: ThingsBoardSession) -> dict[str, Any] | None:
    """Return the exact PurpleAir device when it exists."""

    try:
        payload = session_request(
            session,
            path=f"/api/tenant/devices?deviceName={quote(DEVICE_NAME, safe='')}",
            method="GET",
        )
    except HTTPError as error:
        if error.code == 404:
            return None
        raise
    if payload is None:
        return None
    if not isinstance(payload, dict):
        raise ValueError("ThingsBoard PurpleAir device lookup did not return an object")
    return payload


def create_device(session: ThingsBoardSession) -> dict[str, Any]:
    """Create the dedicated PurpleAir device."""

    payload = session_request(
        session,
        path="/api/device",
        method="POST",
        payload={
            "name": DEVICE_NAME,
            "type": DEVICE_TYPE,
            "label": DEVICE_LABEL,
            "additionalInfo": {
                "gateway": False,
                "overwriteActivityTime": False,
                "description": (
                    "PurpleAir cloud samples collected every ten minutes and mirrored "
                    "to the IHV InfluxDB bucket."
                ),
            },
        },
    )
    if not isinstance(payload, dict):
        raise ValueError("ThingsBoard PurpleAir device creation did not return an object")
    return payload


def ensure_device(session: ThingsBoardSession) -> tuple[dict[str, Any], bool]:
    """Return the idempotently provisioned PurpleAir device and creation status."""

    existing = find_device(session)
    if existing is not None:
        return existing, False
    return create_device(session), True


def device_id(device: dict[str, Any]) -> str:
    """Extract the required ThingsBoard device identifier."""

    identifier = entity_id_from_value(device.get("id"))
    if identifier is None:
        raise ValueError("ThingsBoard PurpleAir device has no ID")
    return identifier


def update_attributes(
    session: ThingsBoardSession,
    *,
    current_device_id: str,
    sensor_url: str,
) -> None:
    """Persist stable PurpleAir source, cadence, and unit provenance."""

    session_request(
        session,
        path=(f"/api/plugins/telemetry/DEVICE/{current_device_id}/attributes/SERVER_SCOPE"),
        method="POST",
        payload={
            "dataSource": "https://api.purpleair.com/v1",
            "purpleAirSensorIndex": SENSOR_INDEX,
            "localEndpoint": sensor_url,
            "collectionIntervalSeconds": 600,
            "sourceAverageSeconds": 120,
            "pmMassUnit": "ug/m3",
            "pressureUnit": "mbar",
            "temperatureUnit": "degF",
            "sourceDocumentation": (
                "https://community.purpleair.com/t/sensor-json-documentation/6917"
            ),
        },
    )


def ensure_public(
    session: ThingsBoardSession,
    *,
    current_device_id: str,
) -> bool:
    """Assign the PurpleAir device to ThingsBoard's Public customer once."""

    info = session_request(
        session,
        path=f"/api/device/info/{current_device_id}",
        method="GET",
    )
    if not isinstance(info, dict):
        raise ValueError("ThingsBoard PurpleAir device-info response is not an object")
    if info.get("customerIsPublic") is True:
        return False
    session_request(
        session,
        path=f"/api/customer/public/device/{current_device_id}",
        method="POST",
    )
    return True


def access_token(session: ThingsBoardSession, *, current_device_id: str) -> str:
    """Return the device-scoped HTTP access token without logging it."""

    credentials = session_request(
        session,
        path=f"/api/device/{current_device_id}/credentials",
        method="GET",
    )
    if not isinstance(credentials, dict):
        raise ValueError("ThingsBoard PurpleAir credentials response is not an object")
    token = credentials.get("credentialsId")
    if credentials.get("credentialsType") != "ACCESS_TOKEN" or not isinstance(token, str):
        raise ValueError("ThingsBoard PurpleAir device does not use an access token")
    return token


__all__ = [
    "DEVICE_LABEL",
    "DEVICE_NAME",
    "DEVICE_TYPE",
    "SENSOR_INDEX",
    "access_token",
    "create_device",
    "device_id",
    "ensure_device",
    "ensure_public",
    "find_device",
    "update_attributes",
]
