"""Regression coverage for ATMOS GDD with explicit KSTS gap filling."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

import dashboard.thingsboard.gdd_daily_contract as gdd_daily_contract
import dashboard.thingsboard.hybrid_gdd_backfill as hybrid_gdd_backfill
import dashboard.thingsboard.hybrid_gdd_records as hybrid_gdd_records
from dashboard.thingsboard.gdd_daily_contract import (
    AIR_TEMPERATURE_KEY,
    ATMOS_GDD_SEASON_YEARS,
    ATMOS41_DEVICE_ID,
    FIRST_GDD_SEASON_YEAR,
    KSTS_DEVICE_ID,
    LATEST_GDD_SEASON_YEAR,
    TIMEZONE,
    accumulate_gdd,
    local_day_bounds,
    season_bounds,
)
from dashboard.thingsboard.hybrid_gdd_backfill import (
    collect_hybrid_temperatures,
    parse_daily_average,
)
from dashboard.thingsboard.hybrid_gdd_records import (
    ATMOS_SOURCE,
    CUMULATIVE_GDD_KEY,
    DAILY_GDD_KEY,
    KSTS_SOURCE,
    MEAN_TEMPERATURE_KEY,
    TEMPERATURE_SOURCE_KEY,
    build_hybrid_records,
    build_ksts_gdd_records,
)
from dashboard.thingsboard.ksts_archive_normalization import (
    KSTS_CUMULATIVE_GDD_KEY,
    KSTS_DAILY_GDD_KEY,
)
from dashboard.thingsboard.thingsboard_telemetry_window_reads import timeseries_path


def test_gdd_policy_records_and_reads_expose_direct_owner_surfaces() -> None:
    """Keep inert policy and pure serialization outside the ThingsBoard read owner."""

    assert gdd_daily_contract.__all__ == [
        "AIR_TEMPERATURE_KEY",
        "ATMOS_GDD_SEASON_YEARS",
        "ATMOS41_DEVICE_ID",
        "BASE_TEMPERATURE_C",
        "DAY_MS",
        "FIRST_GDD_SEASON_YEAR",
        "KSTS_DEVICE_ID",
        "LATEST_GDD_SEASON_YEAR",
        "SEASON_END_DAY",
        "SEASON_END_MONTH",
        "SEASON_START_DAY",
        "SEASON_START_MONTH",
        "TIMEZONE",
        "TIMEZONE_NAME",
        "accumulate_gdd",
        "iter_dates",
        "local_day_bounds",
        "season_bounds",
        "telemetry_timestamp",
    ]
    assert hybrid_gdd_records.__all__ == [
        "ATMOS_SOURCE",
        "CUMULATIVE_GDD_KEY",
        "DAILY_GDD_KEY",
        "KSTS_SOURCE",
        "MEAN_TEMPERATURE_KEY",
        "TEMPERATURE_SOURCE_KEY",
        "build_hybrid_records",
        "build_ksts_gdd_records",
    ]
    assert hybrid_gdd_backfill.__all__ == [
        "collect_hybrid_temperatures",
        "fetch_daily_average",
        "parse_daily_average",
    ]
    moved_names = set(gdd_daily_contract.__all__) | set(hybrid_gdd_records.__all__)
    assert moved_names.isdisjoint(vars(hybrid_gdd_backfill))
    assert "_fetch_timeseries" not in vars(gdd_daily_contract)
    assert "_fetch_timeseries" not in vars(hybrid_gdd_records)


@pytest.mark.parametrize(
    ("temperature_c", "initial_total", "expected"),
    [
        (5.0, 9.0, (0.0, 9.0)),
        (20.0, 9.0, (18.0, 27.0)),
    ],
)
def test_shared_gdd_accumulator_owns_base_50_policy_without_rounding(
    temperature_c: float,
    initial_total: float,
    expected: tuple[float, float],
) -> None:
    """Share the threshold, Fahrenheit-degree conversion, and cumulative update exactly."""

    assert accumulate_gdd(temperature_c, cumulative_gdd_f=initial_total) == expected


def test_local_day_bounds_and_query_follow_daylight_saving_time() -> None:
    """Aggregate each vineyard day exactly instead of drifting after DST."""

    winter_start, winter_end = local_day_bounds(date(2026, 1, 2))
    spring_start, spring_end = local_day_bounds(date(2026, 3, 8))
    assert winter_end - winter_start + 1 == 24 * 60 * 60 * 1000
    assert spring_end - spring_start + 1 == 23 * 60 * 60 * 1000
    path = timeseries_path(
        device_id=ATMOS41_DEVICE_ID,
        keys=(AIR_TEMPERATURE_KEY,),
        start_ts=spring_start,
        end_ts=spring_end,
        interval_ms=spring_end - spring_start + 1,
        limit=1,
        aggregation="AVG",
    )
    assert f"startTs={spring_start}" in path
    assert f"endTs={spring_end}" in path
    assert "agg=AVG" in path
    assert "interval=82800000" in path


def test_shared_gdd_season_contract_owns_tracked_history_and_bounds() -> None:
    """Keep dashboard and series consumers on one explicit vineyard-season contract."""

    start, end = season_bounds(LATEST_GDD_SEASON_YEAR)

    assert FIRST_GDD_SEASON_YEAR == 2020
    assert LATEST_GDD_SEASON_YEAR == 2026
    assert ATMOS_GDD_SEASON_YEARS == (LATEST_GDD_SEASON_YEAR,)
    assert start == datetime(2026, 1, 1, tzinfo=TIMEZONE)
    assert end == datetime(2026, 10, 1, tzinfo=TIMEZONE)


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        ({"airTemperature": [{"ts": 1, "value": "12.5"}]}, 12.5),
        ({"airTemperature": []}, None),
        ({"airTemperature": [{"value": "NaN"}]}, None),
        (None, None),
    ],
)
def test_parse_daily_average_rejects_missing_and_nonfinite_values(
    payload: object,
    expected: float | None,
) -> None:
    """Only finite ThingsBoard aggregates qualify as a daily input."""

    assert parse_daily_average(payload) == expected


def test_daily_average_fetch_uses_the_direct_timeseries_owner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep authenticated query construction outside the GDD domain policy."""

    request: dict[str, object] = {}

    def fake_fetch(_session: object, **kwargs: object) -> object:
        request.update(kwargs)
        return {AIR_TEMPERATURE_KEY: [{"value": "12.5"}]}

    monkeypatch.setattr(hybrid_gdd_backfill, "_fetch_timeseries", fake_fetch)

    assert (
        hybrid_gdd_backfill.fetch_daily_average(
            object(),
            device_id=ATMOS41_DEVICE_ID,
            day=date(2026, 3, 8),
        )
        == 12.5
    )
    start_ts, end_ts = local_day_bounds(date(2026, 3, 8))
    assert request == {
        "device_id": ATMOS41_DEVICE_ID,
        "keys": (AIR_TEMPERATURE_KEY,),
        "start_ts": start_ts,
        "end_ts": end_ts,
        "interval_ms": end_ts - start_ts + 1,
        "limit": 1,
        "aggregation": "AVG",
    }
    assert not hasattr(hybrid_gdd_backfill, "daily_average_path")
    assert not hasattr(hybrid_gdd_backfill, "session_request")


def test_hybrid_records_prefer_atmos_and_mark_ksts_substitutions() -> None:
    """Never blend stations silently and keep the cumulative series Jan-1 based."""

    records, ksts_dates, unresolved_dates = build_hybrid_records(
        [
            (date(2026, 1, 1), 20.0, 30.0),
            (date(2026, 1, 2), None, 15.0),
            (date(2026, 1, 3), None, None),
            (date(2026, 1, 4), 5.0, None),
        ]
    )

    assert ksts_dates == ["2026-01-02"]
    assert unresolved_dates == ["2026-01-03"]
    assert len(records) == 3
    assert records[0]["values"] == {
        DAILY_GDD_KEY: 18.0,
        CUMULATIVE_GDD_KEY: 18.0,
        MEAN_TEMPERATURE_KEY: 20.0,
        TEMPERATURE_SOURCE_KEY: ATMOS_SOURCE,
    }
    assert records[1]["values"] == {
        DAILY_GDD_KEY: 9.0,
        CUMULATIVE_GDD_KEY: 27.0,
        MEAN_TEMPERATURE_KEY: 15.0,
        TEMPERATURE_SOURCE_KEY: KSTS_SOURCE,
    }
    assert records[2]["values"][CUMULATIVE_GDD_KEY] == 27.0
    timestamp = datetime.fromtimestamp(
        records[0]["ts"] / 1000,
        tz=ZoneInfo("America/Los_Angeles"),
    )
    assert (timestamp.hour, timestamp.minute) == (12, 2)


def test_ksts_cumulative_stops_before_a_gap_can_understate_later_values() -> None:
    """Do not present a falsely low cumulative line after a missing KSTS day."""

    records, missing_dates = build_ksts_gdd_records(
        [
            (date(2026, 1, 1), 20.0),
            (date(2026, 1, 2), 15.0),
            (date(2026, 1, 3), None),
            (date(2026, 1, 4), 30.0),
        ]
    )

    assert missing_dates == ["2026-01-03"]
    assert len(records) == 2
    assert records[-1]["values"] == {
        KSTS_DAILY_GDD_KEY: 9.0,
        KSTS_CUMULATIVE_GDD_KEY: 27.0,
    }


def test_collection_queries_both_devices_for_every_day() -> None:
    """Collect independent daily inputs for corrected ATMOS and KSTS lines."""

    calls: list[tuple[str, date]] = []

    def fake_fetch(_session: object, *, device_id: str, day: date) -> float | None:
        calls.append((device_id, day))
        if device_id == ATMOS41_DEVICE_ID and day == date(2026, 1, 1):
            return 12.0
        if device_id == KSTS_DEVICE_ID:
            return 11.0
        return None

    result = collect_hybrid_temperatures(
        object(),
        start_date=date(2026, 1, 1),
        end_date=date(2026, 1, 2),
        fetch_average=fake_fetch,
    )

    assert result == [
        (date(2026, 1, 1), 12.0, 11.0),
        (date(2026, 1, 2), None, 11.0),
    ]
    assert calls == [
        (ATMOS41_DEVICE_ID, date(2026, 1, 1)),
        (KSTS_DEVICE_ID, date(2026, 1, 1)),
        (ATMOS41_DEVICE_ID, date(2026, 1, 2)),
        (KSTS_DEVICE_ID, date(2026, 1, 2)),
    ]
