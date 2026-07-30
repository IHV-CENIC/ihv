"""Own the ThingsBoard lifecycle of the Weather.gov reference device.

The provisioning command and historical KSTS backfill share this module's exact-device
lookup, provenance attributes, visibility assignment, and device-token retrieval. Kubernetes
deployment remains outside this owner so callers can use the reference device without
acquiring cluster-side responsibilities.
"""

from __future__ import annotations

from typing import Any
from urllib.error import HTTPError
from urllib.parse import quote

from dashboard.thingsboard.thingsboard_api import (
    ThingsBoardSession,
    entity_id_from_value,
    session_request,
)
from dashboard.thingsboard.weather_gov_station import (
    VINEYARD_LATITUDE,
    VINEYARD_LONGITUDE,
    WeatherStation,
)


DEVICE_NAME = "NWS KSTS Reference"
DEVICE_LABEL = "KSTS — Santa Rosa/Sonoma County Airport"
DEVICE_TYPE = "default"


def find_device(
    session: ThingsBoardSession,
    device_name: str = DEVICE_NAME,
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


def create_device(session: ThingsBoardSession) -> dict[str, Any]:
    """Create the dedicated KSTS reference device.

    Args:
        session: Authenticated ThingsBoard connection.

    Returns:
        Object-shaped payload for the created device.

    Raises:
        ValueError: If ThingsBoard does not return an object-shaped device.
    """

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
                    "Hourly archive of api.weather.gov KSTS observations for vineyard "
                    "comparison dashboards."
                ),
            },
        },
    )
    if not isinstance(payload, dict):
        raise ValueError("ThingsBoard device creation did not return an object")
    return payload


def ensure_device(session: ThingsBoardSession) -> tuple[dict[str, Any], bool]:
    """Return the idempotently provisioned reference device.

    Args:
        session: Authenticated ThingsBoard connection.

    Returns:
        Device payload and whether this call created it.
    """

    existing = find_device(session)
    if existing is not None:
        return existing, False
    return create_device(session), True


def device_id(device: dict[str, Any]) -> str:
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


def update_station_attributes(
    session: ThingsBoardSession,
    *,
    current_device_id: str,
    station: WeatherStation,
) -> None:
    """Persist source and distance provenance as server attributes.

    Args:
        session: Authenticated ThingsBoard connection.
        current_device_id: Reference device receiving the attributes.
        station: Resolved Weather.gov station and vineyard distance.
    """

    session_request(
        session,
        path=(f"/api/plugins/telemetry/DEVICE/{current_device_id}/attributes/SERVER_SCOPE"),
        method="POST",
        payload={
            "dataSource": "https://api.weather.gov",
            "weatherGovStationId": station.station_id,
            "weatherGovStationName": station.name,
            "stationLatitude": station.latitude,
            "stationLongitude": station.longitude,
            "vineyardLatitude": VINEYARD_LATITUDE,
            "vineyardLongitude": VINEYARD_LONGITUDE,
            "distanceKm": round(station.distance_km, 3),
            "temperatureUnit": "degC",
            "syncLookbackDays": 8,
        },
    )


def access_token(session: ThingsBoardSession, *, current_device_id: str) -> str:
    """Read the device HTTP access token without logging it.

    Args:
        session: Authenticated ThingsBoard connection.
        current_device_id: Reference device whose credentials are requested.

    Returns:
        Dedicated device access token.

    Raises:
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
    """Assign the reference device to ThingsBoard's Public customer.

    Args:
        session: Authenticated ThingsBoard connection.
        current_device_id: Reference device whose public assignment is required.

    Returns:
        ``True`` when this call created the assignment, otherwise ``False``.

    Raises:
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
    "DEVICE_LABEL",
    "DEVICE_NAME",
    "DEVICE_TYPE",
    "access_token",
    "create_device",
    "device_id",
    "ensure_device",
    "ensure_device_public",
    "find_device",
    "update_station_attributes",
]
