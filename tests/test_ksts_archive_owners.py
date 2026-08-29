"""Regression coverage for the direct NOAA KSTS archive owners."""

from __future__ import annotations

import csv
import io
from pathlib import Path

import pytest

import dashboard.thingsboard.hybrid_gdd_backfill as hybrid_gdd
import dashboard.thingsboard.ksts_archive_observations as ksts_observations
import dashboard.thingsboard.ksts_archive_normalization as ksts_normalization
import dashboard.thingsboard.ksts_archive_source as ksts_source
from dashboard.thingsboard.ksts_archive_observations import (
    KstsDailyObservation,
    parse_ksts_daily_observations,
)
from dashboard.thingsboard.ksts_archive_normalization import (
    AIR_TEMPERATURE_KEY,
    DAILY_PRECIPITATION_KEY,
    KSTS_CUMULATIVE_GDD_KEY,
    KSTS_DAILY_GDD_KEY,
    PRECIPITATION_TRACE_KEY,
    RELATIVE_HUMIDITY_KEY,
    normalize_archive_csv,
)
from dashboard.thingsboard.ksts_archive_source import (
    ArchiveYear,
    archive_report,
    archive_source,
    fetch_archive_year,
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
    """Serialize focused NOAA rows for parser tests.

    Args:
        rows: Field dictionaries to write after the stable test header.

    Returns:
        In-memory CSV text accepted by the normalization owner.
    """

    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=FIELDNAMES)
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def test_daily_observation_recovery_has_a_direct_typed_surface() -> None:
    """Keep NOAA row recovery separate from telemetry keys and cumulative GDD."""

    observations, uv_available = parse_ksts_daily_observations(
        _csv_text(
            [
                {
                    "STATION": "72495723213",
                    "DATE": "2020-01-01T23:59:00",
                    "REPORT_TYPE": "SOD",
                    "DailyAverageDryBulbTemperature": "53",
                    "DailyAverageRelativeHumidity": "85",
                    "DailyPrecipitation": "T",
                }
            ]
        ),
        year=2020,
        source_version="LCDv1",
    )

    assert ksts_observations.__all__ == [
        "KstsDailyObservation",
        "parse_ksts_daily_observations",
    ]
    assert observations == [
        KstsDailyObservation(
            day_text="2020-01-01",
            temperature_c=(53 - 32) * 5 / 9,
            humidity=85.0,
            precipitation_mm=0.0,
            precipitation_trace=True,
        )
    ]
    assert uv_available is False
    assert not hasattr(ksts_normalization, "parse_ksts_daily_observations")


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


def test_archive_source_owner_composes_download_with_normalization() -> None:
    """Keep source selection and pure CSV normalization connected through direct owners."""

    source_url = archive_source(2025)[1]
    archive_text = _csv_text(
        [
            {
                "STATION": "USW00023213",
                "DATE": "2025-01-01T00:00:00",
                "REPORT_TYPE": "SOD",
                "DailyAverageDryBulbTemperature": "10",
                "DailyAverageRelativeHumidity": "50",
                "DailyPrecipitation": "0",
            }
        ]
    )

    archive_year = fetch_archive_year(
        2025,
        fetch={source_url: archive_text}.__getitem__,
    )

    assert archive_year.source_url == source_url
    assert archive_year.source_version == "LCDv2"
    assert len(archive_year.records) == 1
    assert archive_year.records[0]["values"][AIR_TEMPERATURE_KEY] == 10.0


def test_ksts_archive_owners_do_not_restore_the_aggregate_import_surface() -> None:
    """Protect the direct source and normalization boundaries from recombination."""

    retired_owner = Path("dashboard/thingsboard/ksts_historical_import.py")
    observation_source = Path(ksts_observations.__file__).read_text(encoding="utf-8")
    consumer_source = "\n".join(
        Path(path).read_text(encoding="utf-8")
        for path in (
            "dashboard/thingsboard/backfill_ksts_historical.py",
            "dashboard/thingsboard/backfill_hybrid_gdd.py",
            "dashboard/thingsboard/gdd_dashboard_widgets.py",
            "dashboard/thingsboard/hybrid_gdd_records.py",
        )
    )

    assert not retired_owner.exists()
    assert not hasattr(ksts_source, "normalize_archive_csv")
    assert not hasattr(ksts_normalization, "ArchiveYear")
    assert not hasattr(ksts_normalization, "TIMEZONE")
    assert not hasattr(hybrid_gdd, "KSTS_CUMULATIVE_GDD_KEY")
    assert not hasattr(hybrid_gdd, "KSTS_DAILY_GDD_KEY")
    assert "def _hourly_mean_by_day" in observation_source
    assert observation_source.count("defaultdict(lambda") == 1
    assert "ksts_historical_import" not in consumer_source
