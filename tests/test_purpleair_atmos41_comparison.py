"""Regression coverage for the proximal PurpleAir/ATMOS 41 comparison."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from dashboard.purpleair.atmos41_comparison import (
    build_comparison_report,
    estimated_humidity,
    estimated_temperature,
    metric_summary,
    timeseries_values,
)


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

    summary = metric_summary(
        {1: 10.0, 2: 20.0, 3: 999.0},
        {1: 8.0, 2: 19.0, 4: 999.0},
    )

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
