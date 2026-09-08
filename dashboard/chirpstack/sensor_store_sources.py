"""Match parity-report devices to their retained ThingsBoard source records.

Every sensor-store reconciler starts from a parity report that names devices by
name and DevEUI, and must resolve each one to a ThingsBoard device record before it
can read frames or telemetry. This module owns that resolution and the
frame-counter key the frame reads need. Frame reads themselves belong to
:mod:`dashboard.chirpstack.sensor_store_frame_reads`.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from dashboard.influxdb.fleet_backfill_sources import read_thingsboard_devices


@dataclass(frozen=True)
class ThingsBoardSourceIndex:
    """Resolve one parity-report device to its ThingsBoard record.

    Attributes:
        by_eui: Device records keyed by lowercase DevEUI.
        by_name: Device records keyed by device name.
    """

    by_eui: Mapping[str, Mapping[str, Any]]
    by_name: Mapping[str, Mapping[str, Any]]

    @classmethod
    def from_connection(cls, connection: Any) -> ThingsBoardSourceIndex:
        """Read the ThingsBoard device inventory once and index it both ways.

        Args:
            connection: Open ThingsBoard database connection.

        Returns:
            The DevEUI and name indexes for every ThingsBoard device.
        """

        devices = read_thingsboard_devices(connection)
        return cls(
            by_eui={
                str(item["dev_eui"]).lower(): item for item in devices if item.get("dev_eui")
            },
            by_name={str(item["name"]): item for item in devices},
        )

    def find(self, *, dev_eui: str, device_name: str) -> Mapping[str, Any] | None:
        """Look up one device's ThingsBoard record, reporting a miss rather than failing.

        DevEUI is tried first, because a device can be renamed in ThingsBoard without
        its DevEUI attribute changing. The name is the fallback for a device whose
        DevEUI attribute was never recorded.

        An audit uses this form, because a device with no ThingsBoard source is a
        finding it must report rather than a reason to stop.

        Args:
            dev_eui: Lowercase DevEUI.
            device_name: Device name.

        Returns:
            The matched ThingsBoard device record, or None when neither key matches.
        """

        return self.by_eui.get(dev_eui) or self.by_name.get(device_name)

    def match(self, *, dev_eui: str, device_name: str) -> Mapping[str, Any]:
        """Find one device's ThingsBoard record, requiring a match.

        A reconciler uses this form, because it is about to read or write against that
        source and cannot proceed without it.

        Args:
            dev_eui: Lowercase DevEUI from the parity report.
            device_name: Device name from the parity report.

        Returns:
            The matched ThingsBoard device record.

        Raises:
            ValueError: If neither the DevEUI nor the name matches a device.
        """

        source = self.find(dev_eui=dev_eui, device_name=device_name)
        if source is None:
            raise ValueError(f"ThingsBoard source is missing for {device_name}")
        return source


def frame_counter_key_id(connection: Any) -> int:
    """Read the telemetry key ID that stores the LoRaWAN frame counter.

    The frame reads join telemetry on this numeric key ID rather than the key name,
    so it is resolved once per run.

    Args:
        connection: Open ThingsBoard database connection.

    Returns:
        The ``f_cnt`` telemetry key ID.

    Raises:
        ValueError: If ThingsBoard has no ``f_cnt`` telemetry key.
    """

    with connection.cursor() as cursor:
        cursor.execute("SELECT key_id FROM key_dictionary WHERE key = 'f_cnt'")
        row = cursor.fetchone()
    if row is None:
        raise ValueError("ThingsBoard has no f_cnt telemetry key")
    return int(row[0])


__all__ = ["ThingsBoardSourceIndex", "frame_counter_key_id"]
