"""Regression coverage for the proximal PurpleAir/ATMOS 41 comparison."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from sensors.purpleair.atmos41 import comparison as atmos41_comparison
from sensors.purpleair.atmos41 import comparison_series as atmos41_comparison_series
from sensors.purpleair.atmos41.comparison import build_comparison_report
from sensors.purpleair.atmos41.comparison_series import (
    estimated_humidity,
    estimated_temperature,
    timeseries_values,
)


REPO_ROOT = Path(__file__).resolve().parents[2]
COMPARISON_MODULE = REPO_ROOT / "sensors/purpleair/atmos41/comparison.py"
COMPARISON_COMMAND = REPO_ROOT / "sensors/purpleair/atmos41/compare.py"


def _timestamp(hour: int, minute: int = 0) -> int:
    """Return one deterministic Pacific-time test timestamp."""

    return int(
        datetime(
            2026,
            8,
            1,
            hour,
            minute,
            tzinfo=ZoneInfo("America/Los_Angeles"),
        ).timestamp()
        * 1000
    )


def test_simple_corrections_preserve_raw_storage_and_cap_humidity() -> None:
    """Apply display-only PurpleAir corrections without changing source dictionaries."""

    temperatures = {1: 90.0}
    humidities = {1: 24.0, 2: 99.0}

    assert estimated_temperature(temperatures) == {1: 82.0}
    assert estimated_humidity(humidities) == {1: 28.0, 2: 100.0}
    assert temperatures == {1: 90.0}
    assert humidities == {1: 24.0, 2: 99.0}


def test_timeseries_values_discards_malformed_and_nonfinite_rows() -> None:
    """Keep the live comparison bounded to numeric timestamped telemetry."""

    payload = {
        "temperatureF": [
            {"ts": 1, "value": "72.5"},
            {"ts": 2, "value": "nan"},
            {"ts": "3", "value": 74},
            {"ts": 4, "value": None},
        ]
    }

    assert timeseries_values(payload, key="temperatureF") == {1: 72.5}


def test_metric_summary_uses_exactly_aligned_timestamps() -> None:
    """Do not compare readings from different aggregation buckets."""

    first, second, unmatched_candidate, unmatched_reference = [
        _timestamp(hour) for hour in (1, 17, 18, 19)
    ]
    report = build_comparison_report(
        purpleair_temperature={first: 10.0, second: 20.0, unmatched_candidate: 999.0},
        purpleair_humidity={first: 10.0, second: 20.0},
        atmos41_temperature_c={
            first: (8.0 - 32) * 5 / 9,
            second: (19.0 - 32) * 5 / 9,
            unmatched_reference: (999.0 - 32) * 5 / 9,
        },
        atmos41_humidity={first: 8.0, second: 19.0},
        start_ts=first,
        end_ts=unmatched_reference,
        interval_ms=1800000,
        purpleair_device_id="purpleair",
        atmos41_device_id="atmos41",
    )
    summary = report["temperatureF"]["rawPurpleAirVsAtmos41"]

    assert summary["sampleCount"] == 2
    assert summary["meanBias"] == 1.5
    assert summary["meanAbsoluteError"] == 1.5
    assert summary["correlation"] == 1.0


def test_report_distinguishes_fixed_offset_from_late_afternoon_heating() -> None:
    """Flag a diurnal temperature excess beyond the overnight enclosure offset."""

    timestamps = [_timestamp(1), _timestamp(2), _timestamp(17), _timestamp(18)]
    report = build_comparison_report(
        purpleair_temperature=dict(zip(timestamps, [68.0, 70.0, 85.0, 90.0], strict=True)),
        purpleair_humidity=dict(zip(timestamps, [20.0, 21.0, 30.0, 31.0], strict=True)),
        atmos41_temperature_c=dict(
            zip(
                timestamps,
                [(54.0 - 32) * 5 / 9, (56.0 - 32) * 5 / 9, 15.6, 16.7],
                strict=True,
            )
        ),
        atmos41_humidity=dict(zip(timestamps, [60.0, 62.0, 48.0, 47.0], strict=True)),
        start_ts=timestamps[0],
        end_ts=timestamps[-1],
        interval_ms=30 * 60 * 1000,
        purpleair_device_id="purpleair-1",
        atmos41_device_id="atmos41-1",
    )

    assessment = report["assessment"]
    assert assessment["solarOrSitingEffectLikely"] is True
    assert assessment["peakCorrectedTemperatureBiasLocalHour"] == 18
    assert assessment["extraPeakVsOvernightTemperatureBiasF"] > 10
    assert assessment["simpleCorrectionReconcilesTemperature"] is False
    assert assessment["simpleCorrectionReconcilesHumidity"] is False
    assert report["temperatureF"]["estimatedOvernightVsAtmos41"]["meanBias"] == pytest.approx(
        6.0
    )


def test_comparison_owners_are_direct_without_report_forwarding() -> None:
    """Keep shared row decoding public and statistical stages private to reports."""
    report_source = COMPARISON_MODULE.read_text(encoding="utf-8")
    command_source = COMPARISON_COMMAND.read_text(encoding="utf-8")

    assert atmos41_comparison.__all__ == [
        "HUMIDITY_RECONCILIATION_MAE_POINTS",
        "SOLAR_SITING_DIURNAL_DELTA_F",
        "TEMPERATURE_RECONCILIATION_MAE_F",
        "build_comparison_report",
    ]
    assert atmos41_comparison_series.__all__ == [
        "HUMIDITY_CORRECTION_POINTS",
        "TEMPERATURE_CORRECTION_F",
        "celsius_to_fahrenheit",
        "estimated_humidity",
        "estimated_temperature",
        "timeseries_values",
    ]
    moved_names = {
        "LOCAL_TIMEZONE",
        "hourly_bias",
        "metric_summary",
        "select_local_hours",
    } | set(atmos41_comparison_series.__all__)
    assert not moved_names.intersection(atmos41_comparison.__dict__)
    assert "_metric_summary(" in report_source
    assert "_series_owner.estimated_temperature" in report_source
    assert "atmos41.comparison_series import timeseries_values" in command_source
