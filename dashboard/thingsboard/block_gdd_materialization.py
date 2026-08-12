"""Materialize corrected block-GDD series as ThingsBoard telemetry records.

This module owns telemetry key families, the plan contract, per-device timestamp merging, and
deterministic result ordering. Source selection and corrected-series composition remain in
:mod:`dashboard.thingsboard.block_gdd_plan`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from dashboard.thingsboard.block_gdd import CorrectedGddPoint, CorrectedGddSeries
from dashboard.thingsboard.gdd_daily_contract import telemetry_timestamp
from dashboard.thingsboard.hybrid_gdd_records import (
    CUMULATIVE_GDD_KEY,
    DAILY_GDD_KEY,
    MEAN_TEMPERATURE_KEY,
    TEMPERATURE_SOURCE_KEY,
)


BLOCK_DAILY_GDD_KEY = "blockDailyGddKstsGapFilled"
BLOCK_CUMULATIVE_GDD_KEY = "blockCumulativeGddKstsGapFilled"
BLOCK_MEAN_TEMPERATURE_KEY = "blockGddDailyMeanTemperature"
BLOCK_TEMPERATURE_SOURCE_KEY = "blockGddTemperatureSource"
BLOCK_SOIL_DAILY_GDD_KEY = "blockDailySoilGddKstsGapFilled"
BLOCK_SOIL_CUMULATIVE_GDD_KEY = "blockCumulativeSoilGddKstsGapFilled"
BLOCK_SOIL_MEAN_TEMPERATURE_KEY = "blockGddDailyMeanSoilTemperature"
BLOCK_SOIL_TEMPERATURE_SOURCE_KEY = "blockGddSoilTemperatureSource"
SOIL_DAILY_GDD_KEY = "dailySoilGddKstsGapFilled"
SOIL_CUMULATIVE_GDD_KEY = "cumulativeSoilGddKstsGapFilled"
SOIL_MEAN_TEMPERATURE_KEY = "gddDailyMeanSoilTemperature"
SOIL_TEMPERATURE_SOURCE_KEY = "gddSoilTemperatureSource"


@dataclass(frozen=True)
class BlockGddPlan:
    """Telemetry records and per-series evidence ready for preview or apply.

    Attributes:
        records_by_device: Timestamp-ordered telemetry batches keyed by ThingsBoard device ID.
        series: Corrected source evidence keyed by block and curve identity.
    """

    records_by_device: dict[str, list[dict[str, Any]]]
    series: dict[str, CorrectedGddSeries]


@dataclass(frozen=True)
class _TelemetryKeys:
    """One complete ThingsBoard key family for a corrected GDD curve."""

    daily: str
    cumulative: str
    mean: str
    source: str


_AIR_KEYS = _TelemetryKeys(
    daily=DAILY_GDD_KEY,
    cumulative=CUMULATIVE_GDD_KEY,
    mean=MEAN_TEMPERATURE_KEY,
    source=TEMPERATURE_SOURCE_KEY,
)
_BLOCK_AIR_KEYS = _TelemetryKeys(
    daily=BLOCK_DAILY_GDD_KEY,
    cumulative=BLOCK_CUMULATIVE_GDD_KEY,
    mean=BLOCK_MEAN_TEMPERATURE_KEY,
    source=BLOCK_TEMPERATURE_SOURCE_KEY,
)
_SOIL_KEYS = _TelemetryKeys(
    daily=SOIL_DAILY_GDD_KEY,
    cumulative=SOIL_CUMULATIVE_GDD_KEY,
    mean=SOIL_MEAN_TEMPERATURE_KEY,
    source=SOIL_TEMPERATURE_SOURCE_KEY,
)
_BLOCK_SOIL_KEYS = _TelemetryKeys(
    daily=BLOCK_SOIL_DAILY_GDD_KEY,
    cumulative=BLOCK_SOIL_CUMULATIVE_GDD_KEY,
    mean=BLOCK_SOIL_MEAN_TEMPERATURE_KEY,
    source=BLOCK_SOIL_TEMPERATURE_SOURCE_KEY,
)


@dataclass
class BlockGddMaterializer:
    """Merge named corrected series into ordered per-device telemetry records."""

    _records: dict[str, dict[int, dict[str, Any]]] = field(default_factory=dict)
    _series: dict[str, CorrectedGddSeries] = field(default_factory=dict)

    def add_slope_air(
        self,
        *,
        name: str,
        device_id: str,
        series: CorrectedGddSeries,
    ) -> None:
        """Materialize one slope-air series with the generic air key family.

        Args:
            name: Stable block/slope report identity.
            device_id: ThingsBoard device that owns the curve.
            series: Corrected daily points and evidence.
        """
        self._add(name=name, device_id=device_id, series=series, keys=_AIR_KEYS)

    def add_block_air(
        self,
        *,
        name: str,
        device_id: str,
        series: CorrectedGddSeries,
    ) -> None:
        """Materialize one block-average air series with block air keys.

        Args:
            name: Stable block report identity.
            device_id: ThingsBoard device that anchors the block curve.
            series: Corrected daily points and evidence.
        """
        self._add(name=name, device_id=device_id, series=series, keys=_BLOCK_AIR_KEYS)

    def add_slope_soil(
        self,
        *,
        name: str,
        device_id: str,
        series: CorrectedGddSeries,
    ) -> None:
        """Materialize one slope-soil series with the generic soil key family.

        Args:
            name: Stable block/slope report identity.
            device_id: ThingsBoard soil device that owns the curve.
            series: Corrected daily points and evidence.
        """
        self._add(name=name, device_id=device_id, series=series, keys=_SOIL_KEYS)

    def add_block_soil(
        self,
        *,
        name: str,
        device_id: str,
        series: CorrectedGddSeries,
    ) -> None:
        """Materialize one block-average soil series with block soil keys.

        Args:
            name: Stable block report identity.
            device_id: ThingsBoard soil device that anchors the block curve.
            series: Corrected daily points and evidence.
        """
        self._add(name=name, device_id=device_id, series=series, keys=_BLOCK_SOIL_KEYS)

    def result(self) -> BlockGddPlan:
        """Return device and timestamp ordered materialization output."""
        records_by_device = {
            device_id: [device_records[ts] for ts in sorted(device_records)]
            for device_id, device_records in sorted(self._records.items())
        }
        return BlockGddPlan(records_by_device=records_by_device, series=self._series)

    def _add(
        self,
        *,
        name: str,
        device_id: str,
        series: CorrectedGddSeries,
        keys: _TelemetryKeys,
    ) -> None:
        """Add one named series to its target device and telemetry key family."""
        self._series[name] = series
        device_records = self._records.setdefault(device_id, {})
        for point in series.points:
            timestamp = telemetry_timestamp(point.day)
            record = device_records.setdefault(timestamp, {"ts": timestamp, "values": {}})
            record["values"].update(_point_values(point, keys))


def _point_values(
    point: CorrectedGddPoint,
    keys: _TelemetryKeys,
) -> dict[str, float | str]:
    """Map one corrected point onto one complete telemetry key family."""
    return {
        keys.daily: point.daily_gdd_f,
        keys.cumulative: point.cumulative_gdd_f,
        keys.mean: point.mean_temperature_c,
        keys.source: point.source,
    }


__all__ = [
    "BLOCK_CUMULATIVE_GDD_KEY",
    "BLOCK_DAILY_GDD_KEY",
    "BLOCK_MEAN_TEMPERATURE_KEY",
    "BLOCK_SOIL_CUMULATIVE_GDD_KEY",
    "BLOCK_SOIL_DAILY_GDD_KEY",
    "BLOCK_SOIL_MEAN_TEMPERATURE_KEY",
    "BLOCK_SOIL_TEMPERATURE_SOURCE_KEY",
    "BLOCK_TEMPERATURE_SOURCE_KEY",
    "SOIL_CUMULATIVE_GDD_KEY",
    "SOIL_DAILY_GDD_KEY",
    "SOIL_MEAN_TEMPERATURE_KEY",
    "SOIL_TEMPERATURE_SOURCE_KEY",
    "BlockGddMaterializer",
    "BlockGddPlan",
]
