"""Define the Weather.gov ThingsBoard reference-device profile and attributes."""

from __future__ import annotations

from typing import Any

from dashboard.thingsboard.thingsboard_reference_device import ReferenceDeviceProfile
from dashboard.thingsboard.weather_gov_station import (
    VINEYARD_LATITUDE,
    VINEYARD_LONGITUDE,
    WeatherStation,
)


DEVICE_PROFILE = ReferenceDeviceProfile(
    name="NWS KSTS Reference",
    label="KSTS - Santa Rosa/Sonoma County Airport",
    device_type="default",
    description=(
        "Hourly archive of api.weather.gov KSTS observations for vineyard comparison "
        "dashboards."
    ),
)


def station_attributes(station: WeatherStation) -> dict[str, Any]:
    """Return source and distance provenance for one resolved station.

    Args:
        station: Resolved Weather.gov station and vineyard distance.

    Returns:
        Server-scope ThingsBoard attributes for the reference device.
    """

    return {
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
    }


__all__ = ["DEVICE_PROFILE", "station_attributes"]
