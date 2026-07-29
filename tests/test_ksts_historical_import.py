"""Regression coverage for the NOAA KSTS historical climate backfill."""

from __future__ import annotations

import csv
import io

import pytest

from dashboard.thingsboard.ksts_historical_import import (
    AIR_TEMPERATURE_KEY,
    DAILY_PRECIPITATION_KEY,
    KSTS_CUMULATIVE_GDD_KEY,
    KSTS_DAILY_GDD_KEY,
    PRECIPITATION_TRACE_KEY,
    RELATIVE_HUMIDITY_KEY,
    ArchiveYear,
    archive_report,
    archive_source,
    normalize_archive_csv,
)


FIELDNAMES = (
    "STATION",
    "DATE",
    "REPORT_TYPE",
    "HourlyRelativeHumidity",
    "HourlyDryBulbTemperature",
    "DailyAverageDryBulbTemperature",
    "DailyAverageRelativeHumidity",
    "DailyPrecipitation",
)


def _csv_text(rows: list[dict[str, str]]) -> str:
    """Serialize focused NOAA rows for parser tests."""

    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=FIELDNAMES)
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def test_lcd_v1_daily_summary_converts_imperial_units_and_trace_rain() -> None:
    """Normalize the superseded archive years without losing trace precipitation."""

    records, uv_available = normalize_archive_csv(
        _csv_text(
            [
                {
                    "STATION": "72495723213",
                    "DATE": "2020-01-01T23:59:00",
                    "REPORT_TYPE": "SOD",
                    "HourlyRelativeHumidity": "",
                    "DailyAverageDryBulbTemperature": "53",
                    "DailyAverageRelativeHumidity": "85",
                    "DailyPrecipitation": "T",
                }
            ]
        ),
        year=2020,
        source_version="LCDv1",
    )

    assert uv_available is False
    assert len(records) == 1
    assert records[0]["values"] == {
        AIR_TEMPERATURE_KEY: pytest.approx(11.6667),
        KSTS_DAILY_GDD_KEY: pytest.approx(3.0),
        KSTS_CUMULATIVE_GDD_KEY: pytest.approx(3.0),
        RELATIVE_HUMIDITY_KEY: 85.0,
        DAILY_PRECIPITATION_KEY: 0.0,
        PRECIPITATION_TRACE_KEY: True,
    }


def test_lcd_v2_derives_equal_weighted_hourly_humidity() -> None:
    """Fill absent daily humidity without letting special reports overweight an hour."""

    records, uv_available = normalize_archive_csv(
        _csv_text(
            [
                {
                    "STATION": "USW00023213",
                    "DATE": "2026-01-01T00:10:00",
                    "REPORT_TYPE": "FM-16",
                    "HourlyRelativeHumidity": "80",
                },
                {
                    "STATION": "USW00023213",
                    "DATE": "2026-01-01T00:53:00",
                    "REPORT_TYPE": "FM-15",
                    "HourlyRelativeHumidity": "100",
                },
                {
                    "STATION": "USW00023213",
                    "DATE": "2026-01-01T01:53:00",
                    "REPORT_TYPE": "FM-15",
                    "HourlyRelativeHumidity": "60",
                },
                {
                    "STATION": "USW00023213",
                    "DATE": "2026-01-01T00:00:00",
                    "REPORT_TYPE": "SOD",
                    "DailyAverageDryBulbTemperature": "11.7",
                    "DailyAverageRelativeHumidity": "",
                    "DailyPrecipitation": "20.1",
                },
            ]
        ),
        year=2026,
        source_version="LCDv2",
    )

    assert uv_available is False
    assert records[0]["values"] == {
        AIR_TEMPERATURE_KEY: 11.7,
        KSTS_DAILY_GDD_KEY: 3.06,
        KSTS_CUMULATIVE_GDD_KEY: 3.06,
        RELATIVE_HUMIDITY_KEY: 75.0,
        DAILY_PRECIPITATION_KEY: 20.1,
        PRECIPITATION_TRACE_KEY: False,
    }


def test_lcd_v2_derives_temperature_when_daily_summary_is_missing() -> None:
    """Use equally weighted hourly observations when NOAA omits a daily mean."""

    records, _uv_available = normalize_archive_csv(
        _csv_text(
            [
                {
                    "STATION": "USW00023213",
                    "DATE": "2026-07-01T05:53:00",
                    "REPORT_TYPE": "FM-15",
                    "HourlyDryBulbTemperature": "8",
                },
                {
                    "STATION": "USW00023213",
                    "DATE": "2026-07-01T06:10:00",
                    "REPORT_TYPE": "FM-16",
                    "HourlyDryBulbTemperature": "10",
                },
                {
                    "STATION": "USW00023213",
                    "DATE": "2026-07-01T06:53:00",
                    "REPORT_TYPE": "FM-15",
                    "HourlyDryBulbTemperature": "12",
                },
                {
                    "STATION": "USW00023213",
                    "DATE": "2026-07-01T00:00:00",
                    "REPORT_TYPE": "SOD",
                    "DailyAverageDryBulbTemperature": "",
                },
            ]
        ),
        year=2026,
        source_version="LCDv2",
    )

    assert records[0]["values"][AIR_TEMPERATURE_KEY] == 9.5


def test_archive_sources_and_report_make_uv_absence_explicit() -> None:
    """Use the correct NOAA generation and never imply KSTS measured UV."""

    assert archive_source(2024) == (
        "LCDv1",
        (
            "https://www.ncei.noaa.gov/data/local-climatological-data/"
            "access/2024/72495723213.csv"
        ),
    )
    assert archive_source(2025) == (
        "LCDv2",
        (
            "https://www.ncei.noaa.gov/oa/local-climatological-data/v2/"
            "access/2025/LCD_USW00023213_2025.csv"
        ),
    )
    report = archive_report(
        [
            ArchiveYear(
                year=2020,
                source_version="LCDv1",
                source_url="https://example.invalid/2020.csv",
                records=[
                    {
                        "ts": 1,
                        "values": {
                            AIR_TEMPERATURE_KEY: 10,
                            DAILY_PRECIPITATION_KEY: 0,
                        },
                    }
                ],
                uv_available=False,
            )
        ]
    )

    assert report["records"] == 1
    assert report["fieldCounts"] == {
        AIR_TEMPERATURE_KEY: 1,
        DAILY_PRECIPITATION_KEY: 1,
    }
    assert report["uv"] == {
        "available": False,
        "status": "not measured by the KSTS ASOS archive",
    }
