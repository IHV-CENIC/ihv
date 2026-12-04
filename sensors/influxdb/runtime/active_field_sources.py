"""Own the fixed active-fleet field identities used by the ingest watchdog.

Source measurements reuse the verified notebook contracts. The roster follows the
25 active LoRaWAN devices in CHIRPSTACK.md. It excludes the uncommissioned RAK
prototype and EM300-DI, which has no IHV deployment. Discovery must not remove missing
devices.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING or __package__:
    from sensors.influxdb.sensor_notebook_sources import (
        sensor_notebook_spec,
        ATMOS41_RAW_MEASUREMENT,
    )
else:
    from sensor_notebook_sources import sensor_notebook_spec, ATMOS41_RAW_MEASUREMENT


class FieldSource(NamedTuple):
    """Identify one required source field independently of mutable device names."""

    dev_eui: str
    device_name: str
    measurement: str
    field: str = "value"


# Stable identities retained in the reviewed active-fleet delivery audit.
_DEVICES = (
    ("EM500-CO2-915M-1", "24e124126f015410"),
    ("EM500-CO2-915M-2", "24e124126f015418"),
    ("EM500-CO2-915M-3", "24e124126f211868"),
    ("EM500-CO2-915M-4", "24e124126f218775"),
    ("EM500-CO2-915M-5", "24e124126f426180"),
    ("EM500-CO2-915M-6", "24e124126f427032"),
    ("EM500-CO2-915M-7", "24e124126f427423"),
    ("EM500-CO2-915M-8", "24e124126f427446"),
    ("EM500-PP-4842", "24e124126e471477"),
    ("SDI-12-LS-US915-1", "a8404111f05c5ef9"),
    ("SDI-12-LS-US915-2", "a8404185fc5c53fe"),
    ("SDI-12-LS-US915-3", "a8404166ab5c5efb"),
    ("SDI-12-LS-US915-4", "a840415a365f1055"),
    ("SDI-12-LS-US915-5", "a840412d525f1056"),
    ("SDI-12-LS-US915-6", "a8404117585fd05d"),
    ("SE01-LS-1", "a8404169155dcab2"),
    ("SE01-LS-2", "a84041d4915dcaab"),
    ("SE01-LS-3", "a8404101e35dd92b"),
    ("SE01-LS-4", "a840412f365dd933"),
    ("SE0X-LS-1", "a84041d7245dcd90"),
    ("SE0X-LS-2", "a840418ea85dcd91"),
    ("SE0X-LS-3", "a840417c755dd3cf"),
    ("SE0X-LS-4", "a84041d8ec5dcd94"),
    ("SenseCAP-S2103-CO2-1", "2cf7f1c06220001b"),
    ("SenseCAP-S2103-CO2-2", "2cf7f1c06220006f"),
)


def active_fields() -> tuple[FieldSource, ...]:
    """Return every required active-device field from the approved source contracts."""
    fields: list[FieldSource] = []
    for name, dev_eui in _DEVICES:
        if name.startswith("EM500-CO2-"):
            measurements = sensor_notebook_spec("em500", name).measurements
        elif name.startswith("SE01-"):
            measurements = sensor_notebook_spec("se01", name).measurements
        elif name.startswith("SE0X-"):
            measurements = sensor_notebook_spec("se0x", name).measurements
        elif name.startswith("SenseCAP-"):
            measurements = sensor_notebook_spec("sensecap", name).measurements
        elif name == "EM500-PP-4842":
            measurements = ("device_frmpayload_data_pressure",)
        elif name == "SDI-12-LS-US915-6":
            measurements = ("device_frmpayload_data_uv_a_irradiance_w_m2",)
        else:
            # ATMOS and matric scalar outputs share the verified SDI response source.
            measurements = (ATMOS41_RAW_MEASUREMENT,)
        fields.extend(FieldSource(dev_eui, name, measurement) for measurement in measurements)
    return tuple(fields)
