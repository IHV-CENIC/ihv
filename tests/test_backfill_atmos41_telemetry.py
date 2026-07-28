"""Regression coverage for ATMOS raw-packet backfill planning."""

from __future__ import annotations

from urllib.error import HTTPError

import pytest

from dashboard.thingsboard import backfill_atmos41_telemetry
from dashboard.thingsboard.backfill_atmos41_telemetry import (
    BACKFILL_KEYS,
    chunk_ranges,
    missing_backfill_records,
    parse_atmos41_r0,
    write_batch_with_retries,
)


RAW_R0 = "0+1004.1+0.000+0+0+2.31+95.5+3.65+26.2+1.89+100.79+0.55+28.9+0.0-1.5+0-0.22+2."


def test_parse_atmos41_r0_keeps_the_backfill_only_measurements() -> None:
    """Match the production JavaScript normalizer's field order and humidity scale."""

    assert parse_atmos41_r0(RAW_R0) == {
        "atmos41Precipitation": 0.0,
        "Strikes": 0.0,
        "StrikeDistance": 0.0,
        "gustWindSpeed": 3.65,
        "vaporPressure": 1.89,
        "atmosphericPressure": 100.79,
        "relativeHumidityFraction": 0.55,
        "relativeHumidity": 55.0,
        "humiditySensorTemperature": 28.9,
        "xOrientation": 0.0,
        "yOrientation": -1.5,
        "northWindSpeed": -0.22,
        "eastWindSpeed": 2.0,
    }
    assert parse_atmos41_r0("malformed raw response") is None


def test_missing_backfill_records_does_not_replace_existing_values() -> None:
    """Replay only absent fields, preserving an already-normalized live timestamp."""

    records, invalid_rows = missing_backfill_records(
        [{"ts": 1000, "value": RAW_R0}, {"ts": 2000, "value": "broken"}],
        known_timestamps={
            key: ({1000} if key == "gustWindSpeed" else set()) for key in BACKFILL_KEYS
        },
    )
    assert invalid_rows == 1
    assert records == [
        {
            "ts": 1000,
            "values": {
                key: value
                for key, value in parse_atmos41_r0(RAW_R0).items()
                if key != "gustWindSpeed"
            },
        }
    ]


def test_chunk_ranges_are_complete_and_non_overlapping() -> None:
    """Keep resumable read windows inclusive without duplicate boundary timestamps."""

    assert list(chunk_ranges(10, 20, 4)) == [(10, 13), (14, 17), (18, 20)]


def test_write_batch_retries_a_transient_http_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Retry a failed write with bounded exponential delay before marking it durable."""

    attempts = 0
    delays: list[float] = []

    def fake_request(*_args: object, **_kwargs: object) -> None:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise HTTPError("https://thingsboard.invalid", 500, "error", {}, None)

    monkeypatch.setattr(backfill_atmos41_telemetry, "session_request", fake_request)

    retries, failure = write_batch_with_retries(
        object(),
        path="/api/test",
        batch=[{"ts": 1, "values": {"gustWindSpeed": 1.0}}],
        max_attempts=3,
        retry_delay_seconds=2,
        sleep=delays.append,
    )

    assert retries == 1
    assert failure is None
    assert attempts == 2
    assert delays == [2]


def test_write_batch_reports_the_terminal_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Preserve the final write error after the configured retry bound is exhausted."""

    monkeypatch.setattr(
        backfill_atmos41_telemetry,
        "session_request",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            HTTPError("https://thingsboard.invalid", 503, "unavailable", {}, None)
        ),
    )

    retries, failure = write_batch_with_retries(
        object(),
        path="/api/test",
        batch=[{"ts": 1, "values": {"gustWindSpeed": 1.0}}],
        max_attempts=2,
        retry_delay_seconds=0,
        sleep=lambda _: None,
    )

    assert retries == 1
    assert failure == "HTTPError: HTTP Error 503: unavailable"
