"""Tests for official NCEI Daily Summaries KSTS gap recovery."""

from __future__ import annotations

from datetime import date, datetime

import pytest

from sensors.thingsboard.gdd.daily_contract import TIMEZONE
from sensors.thingsboard.gdd.ksts_archive_normalization import AIR_TEMPERATURE_KEY
from sensors.thingsboard.gdd.ksts_daily_summary_gaps import (
    KSTS_STATION_ID,
    SOURCE_KEY,
    daily_summary_url,
    fetch_daily_summaries,
    missing_summary_records,
    normalize_daily_summaries,
)


def test_daily_summary_fetch_uses_the_injected_source_reader() -> None:
    """Keep normalization directly testable without replacing shared transport internals."""

    calls: list[str] = []
    summaries = fetch_daily_summaries(
        date(2026, 7, 20),
        date(2026, 7, 20),
        fetch_json=lambda url: (
            calls.append(url)
            or [{"STATION": KSTS_STATION_ID, "DATE": "2026-07-20", "TAVG": "19.2"}]
        ),
    )

    assert calls == [daily_summary_url(date(2026, 7, 20), date(2026, 7, 20))]
    assert [(summary.day, summary.mean_temperature_c) for summary in summaries] == [
        (date(2026, 7, 20), 19.2)
    ]


def test_daily_summary_url_requests_metric_ksts_temperature_fields() -> None:
    """Keep the fallback on the official station and bounded daily dataset."""

    url = daily_summary_url(date(2026, 7, 20), date(2026, 7, 21))

    assert "dataset=daily-summaries" in url
    assert "dataTypes=TAVG%2CTMAX%2CTMIN" in url
    assert f"stations={KSTS_STATION_ID}" in url
    assert "startDate=2026-07-20" in url
    assert "endDate=2026-07-21" in url
    assert "units=metric" in url


def test_normalization_prefers_tavg_then_uses_tmin_tmax_mean() -> None:
    """Use the direct daily average when present and document the bounded fallback."""

    summaries = normalize_daily_summaries(
        [
            {
                "STATION": KSTS_STATION_ID,
                "DATE": "2026-07-20",
                "TAVG": "19.2",
                "TMAX": "27.8",
                "TMIN": "13.3",
            },
            {
                "STATION": KSTS_STATION_ID,
                "DATE": "2026-07-21",
                "TMAX": "34.4",
                "TMIN": "14.4",
            },
            {
                "STATION": "OTHER",
                "DATE": "2026-07-21",
                "TAVG": "50",
            },
        ]
    )

    assert [
        (summary.day, summary.mean_temperature_c, summary.source) for summary in summaries
    ] == [
        (date(2026, 7, 20), 19.2, "NCEI Daily Summaries TAVG"),
        (date(2026, 7, 21), 24.4, "NCEI Daily Summaries TMIN/TMAX mean"),
    ]


def test_missing_records_preserve_archive_timestamp_and_source() -> None:
    """Write only absent dates at the canonical local 12:01 archive timestamp."""

    summaries = normalize_daily_summaries(
        [
            {
                "STATION": KSTS_STATION_ID,
                "DATE": "2026-07-20",
                "TMAX": "27.8",
                "TMIN": "13.3",
            },
            {
                "STATION": KSTS_STATION_ID,
                "DATE": "2026-07-21",
                "TMAX": "34.4",
                "TMIN": "14.4",
            },
        ]
    )

    records = missing_summary_records(summaries, known_dates={date(2026, 7, 20)})

    assert len(records) == 1
    timestamp = datetime.fromtimestamp(records[0]["ts"] / 1000, tz=TIMEZONE)
    assert (timestamp.date(), timestamp.hour, timestamp.minute) == (
        date(2026, 7, 21),
        12,
        1,
    )
    assert records[0]["values"] == {
        AIR_TEMPERATURE_KEY: 24.4,
        SOURCE_KEY: "NCEI Daily Summaries TMIN/TMAX mean",
    }


def test_normalization_rejects_duplicate_station_dates() -> None:
    """Never pick one of two conflicting official rows silently."""

    row = {"STATION": KSTS_STATION_ID, "DATE": "2026-07-20", "TAVG": "20"}
    with pytest.raises(ValueError, match="duplicate KSTS date"):
        normalize_daily_summaries([row, row])
