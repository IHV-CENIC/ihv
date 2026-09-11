"""Metric catalog and device selection for device-health dashboards."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from sensors.thingsboard.thingsboard_telemetry_helpers import telemetry_key_names
from sensors.dashboard.thingsboard.thingsboard_widget_shells import stable_widget_id


@dataclass(frozen=True)
class MetricSpec:
    """Configuration for one generated device-health dashboard metric widget.

    Attributes:
        title: Widget title shown in the generated dashboard.
        keys: Telemetry keys to try in preference order for this metric.
        units: Unit label applied to generated data keys and the y-axis.
        decimals: Decimal precision applied to generated data keys.
    """

    title: str
    keys: tuple[str, ...]
    units: str
    decimals: int


@dataclass(frozen=True)
class SelectedMetricDevice:
    """Device and telemetry key selected for one generated health metric widget.

    Attributes:
        device_id: ThingsBoard device ID used when retargeting the template datasource.
        device_name: Device name used for datasource names and telemetry labels.
        key_name: Telemetry key selected from the metric's candidate key list.
    """

    device_id: str
    device_name: str
    key_name: str


COLOR_PALETTE = [
    "#1F6BDD",
    "#4CAF50",
    "#F44336",
    "#FF9800",
    "#9C27B0",
    "#009688",
    "#795548",
    "#607D8B",
    "#3F51B5",
    "#8BC34A",
    "#E91E63",
    "#FFC107",
]


METRIC_SPECS = (
    MetricSpec(
        title="Battery Level",
        keys=("status_battery_level",),
        units="%",
        decimals=0,
    ),
    MetricSpec(
        title="Battery Telemetry",
        keys=("data_BAT", "data_battery"),
        units="%",
        decimals=0,
    ),
    MetricSpec(
        title="Battery Voltage",
        keys=("data_BatV",),
        units="V",
        decimals=2,
    ),
    MetricSpec(
        title="RSSI",
        keys=("rssi",),
        units="dBm",
        decimals=0,
    ),
    MetricSpec(
        title="SNR",
        keys=("snr",),
        units="dB",
        decimals=1,
    ),
    MetricSpec(
        title="Link Margin",
        keys=("status_margin",),
        units="dB",
        decimals=1,
    ),
    MetricSpec(
        title="Frame Counter",
        keys=("f_cnt",),
        units="",
        decimals=0,
    ),
    MetricSpec(
        title="Device Status",
        keys=("data_device_status",),
        units="",
        decimals=0,
    ),
)


def widget_id_for_metric(title: str) -> str:
    """Derive a stable widget UUID for one metric title."""
    return stable_widget_id("device-health", title)


def select_devices(
    devices: list[dict[str, Any]],
    candidate_keys: Sequence[str],
) -> list[SelectedMetricDevice]:
    """Select devices that expose at least one candidate telemetry key for a metric.

    Args:
        devices: Telemetry inventory device records from the shared ThingsBoard inventory
            helper.
        candidate_keys: Metric-specific telemetry keys ordered by preference.

    Returns:
        Devices with the first matching telemetry key selected, sorted by device name.
    """
    selected: list[SelectedMetricDevice] = []
    for device in sorted(devices, key=lambda item: str(item.get("name", ""))):
        key_set = telemetry_key_names(device)
        if key_set is None:
            continue
        for key_name in candidate_keys:
            if key_name in key_set:
                selected.append(
                    SelectedMetricDevice(
                        device_id=str(device.get("id", "")),
                        device_name=str(device.get("name", "unknown-device")),
                        key_name=key_name,
                    )
                )
                break
    return selected
