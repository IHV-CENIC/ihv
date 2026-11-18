"""Durable provenance policy for sensor altitudes derived from reference devices."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from common.values.text_values import collapsed_text as _collapsed_text


@dataclass(frozen=True)
class DerivedAltitudeReference:
    """Identify one target sensor and the canonical source of its derived ASL altitude."""

    device_name: str
    dev_eui: str
    status: str
    reference_sensor_id: str
    reference_sensor_name: str


DERIVED_ALTITUDE_REFERENCES = (
    DerivedAltitudeReference(
        device_name="Apogee SU-221 UV",
        dev_eui="a8404117585fd05d",
        status="derived_co_mounted",
        reference_sensor_id="sensor:sdi-12-ls-us915-3",
        reference_sensor_name="SDI-12-LS-US915-3",
    ),
    DerivedAltitudeReference(
        device_name="EM500-PP-4842",
        dev_eui="24e124126e471477",
        status="derived_shared_office_reference",
        reference_sensor_id="sensor:sensecap-s2103-co2-2",
        reference_sensor_name="SenseCAP-S2103-CO2-2",
    ),
    DerivedAltitudeReference(
        device_name="SenseCAP-S2103-CO2-1",
        dev_eui="2cf7f1c06220001b",
        status="derived_shared_office_reference",
        reference_sensor_id="sensor:sensecap-s2103-co2-2",
        reference_sensor_name="SenseCAP-S2103-CO2-2",
    ),
)


def derived_altitude_provenance(
    *,
    device_name: Any = "",
    dev_eui: Any = "",
) -> dict[str, str]:
    """Return persistent PostGIS record metadata for a known derived altitude."""

    normalized_name = _collapsed_text(device_name).casefold()
    normalized_eui = _collapsed_text(dev_eui).lower()
    for reference in DERIVED_ALTITUDE_REFERENCES:
        if (
            normalized_name == reference.device_name.casefold()
            or normalized_eui == reference.dev_eui
        ):
            return {
                "altitude_status": reference.status,
                "altitude_reference_sensor_id": reference.reference_sensor_id,
                "altitude_reference_sensor_name": reference.reference_sensor_name,
            }
    return {}


__all__ = [
    "DERIVED_ALTITUDE_REFERENCES",
    "DerivedAltitudeReference",
    "derived_altitude_provenance",
]
