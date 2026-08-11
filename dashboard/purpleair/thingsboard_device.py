"""Define the PurpleAir ThingsBoard reference-device profile and attributes."""

from __future__ import annotations

from typing import Any

from dashboard.thingsboard.thingsboard_reference_device import ReferenceDeviceProfile


SENSOR_INDEX = "286076"
DEVICE_PROFILE = ReferenceDeviceProfile(
    name="PurpleAir IHV",
    label="PurpleAir — Iron Horse Vineyards",
    device_type="air-quality",
    description=(
        "PurpleAir cloud samples collected every ten minutes and mirrored "
        "to the IHV InfluxDB bucket."
    ),
)


def server_attributes(sensor_url: str) -> dict[str, Any]:
    """Return stable PurpleAir source, cadence, and unit provenance.

    Args:
        sensor_url: Collector-local PurpleAir JSON endpoint.

    Returns:
        Server-scope ThingsBoard attributes for the dedicated device.
    """

    return {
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
    }


__all__ = ["DEVICE_PROFILE", "SENSOR_INDEX", "server_attributes"]
