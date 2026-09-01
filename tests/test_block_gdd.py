"""Regression coverage for corrected block-level air and soil GDD materialization."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Any

import dashboard.thingsboard.block_gdd as core_owner
import dashboard.thingsboard.block_gdd_materialization as materialization_owner
import dashboard.thingsboard.block_gdd_plan as plan_owner
import dashboard.thingsboard.block_gdd_reporting as reporting_owner
import pytest
from dashboard.thingsboard import backfill_block_gdd as backfill_command
from dashboard.thingsboard.block_gdd import (
    build_corrected_gdd_series,
    build_ksts_fallback,
    ksts_fallback_spec,
)
from dashboard.thingsboard.block_gdd_materialization import (
    BLOCK_CUMULATIVE_GDD_KEY,
    BLOCK_SOIL_CUMULATIVE_GDD_KEY,
    BLOCK_TEMPERATURE_SOURCE_KEY,
    SOIL_CUMULATIVE_GDD_KEY,
    SOIL_MEAN_TEMPERATURE_KEY,
    SOIL_TEMPERATURE_SOURCE_KEY,
)
from dashboard.thingsboard.block_gdd_plan import build_block_gdd_plan
from dashboard.thingsboard.block_gdd_reporting import (
    build_block_gdd_report,
    build_co2_coverage_report,
)
from dashboard.thingsboard.block_gdd_sources import (
    BlockGddSources,
    TemperatureDevice,
    resolve_block_gdd_sources,
)
from dashboard.thingsboard.block_gdd_telemetry import (
    daily_means_from_rows,
    ksts_daily_means_from_rows,
)
from dashboard.thingsboard.gdd_daily_contract import TIMEZONE
from dashboard.thingsboard.hybrid_gdd_records import (
    CUMULATIVE_GDD_KEY,
    TEMPERATURE_SOURCE_KEY,
)
from scripts.json_helpers import load_json_object

BLOCK_GDD_CORE = Path("dashboard/thingsboard/block_gdd.py")
BLOCK_GDD_PLAN = Path("dashboard/thingsboard/block_gdd_plan.py")
BLOCK_GDD_REPORTING = Path("dashboard/thingsboard/block_gdd_reporting.py")
BLOCK_GDD_COMMAND = Path("dashboard/thingsboard/backfill_block_gdd.py")


def test_corrected_series_core_excludes_materialization_ownership() -> None:
    """Prevent telemetry key and device-plan composition from returning to the math core."""
    source = BLOCK_GDD_CORE.read_text(encoding="utf-8")

    assert "BlockGddSources" not in source
    assert "def build_block_gdd_plan" not in source
    assert "BLOCK_CUMULATIVE_GDD_KEY" not in source
    assert core_owner.__all__ == [
        "CorrectedGddPoint",
        "CorrectedGddSeries",
        "KstsFallbackKind",
        "KstsFallbackSpec",
        "build_corrected_gdd_series",
        "build_ksts_fallback",
        "ksts_fallback_spec",
    ]
    for retired_name in (
        "CO2_KSTS_OFFSET_C",
        "KSTS_CO2_CORRECTED_SOURCE",
        "KSTS_SOIL_CORRECTED_SOURCE",
        "SOIL_KSTS_OFFSET_C",
        "build_co2_ksts_fallback",
        "build_soil_ksts_fallback",
    ):
        assert not hasattr(core_owner, retired_name)


def test_materialization_owner_is_direct_without_plan_reexports() -> None:
    """Keep telemetry contracts and record merging out of source-specific planning."""
    source = BLOCK_GDD_PLAN.read_text(encoding="utf-8")

    assert plan_owner.__all__ == ["build_block_gdd_plan"]
    assert "BlockGddMaterializer" in materialization_owner.__all__
    assert "BlockGddPlan" in materialization_owner.__all__
    assert "BlockGddSeriesKind" in materialization_owner.__all__
    assert all(name not in vars(plan_owner) for name in materialization_owner.__all__)
    assert "_materialization.BlockGddMaterializer" in source
    assert ".add_series(" in source
    for retired_method in (
        "add_slope_air",
        "add_block_air",
        "add_slope_soil",
        "add_block_soil",
    ):
        assert not hasattr(materialization_owner.BlockGddMaterializer, retired_method)
    assert "class BlockGddPlan" not in source
    assert "BLOCK_CUMULATIVE_GDD_KEY =" not in source


def test_materializer_rejects_unknown_series_kinds_before_mutation() -> None:
    """Fail closed instead of routing a new curve onto an arbitrary telemetry key family."""

    day = date(2026, 1, 1)
    series = build_corrected_gdd_series(
        [day],
        source_components=({day: 20.0},),
        ksts_temperatures={},
        source_label="test",
    )
    unsupported_kind: Any = "daily-air"
    materializer = materialization_owner.BlockGddMaterializer()

    with pytest.raises(ValueError, match="unsupported block GDD series kind: daily-air"):
        materializer.add_series(
            kind=unsupported_kind,
            name="P:test",
            device_id="device-id",
            series=series,
        )

    assert materializer.result().records_by_device == {}
    assert materializer.result().series == {}


def test_reporting_owner_is_direct_and_credential_free() -> None:
    """Keep stable evidence construction out of live command orchestration."""

    reporting_source = BLOCK_GDD_REPORTING.read_text(encoding="utf-8")
    command_source = BLOCK_GDD_COMMAND.read_text(encoding="utf-8")

    assert reporting_owner.__all__ == [
        "build_block_gdd_report",
        "build_co2_coverage_report",
    ]
    assert "block_gdd_reporting import build_block_gdd_report" in command_source
    assert "def build_block_gdd_report(" not in command_source
    assert "def build_co2_coverage_report(" not in command_source
    assert "def _series_report(" not in command_source
    assert not hasattr(backfill_command, "build_co2_coverage_report")
    for live_dependency in (
        "argparse",
        "load_authenticated_session",
        "write_batch_with_retries",
        "write_json",
    ):
        assert live_dependency not in reporting_source


def test_tracked_inventory_resolves_exact_block_temperature_sources() -> None:
    """Protect the current two-air-plus-one-quad source contract for every block."""

    sources = resolve_block_gdd_sources(
        load_json_object(Path("dashboard/thingsboard/thingsboard_telemetry_keys.json")),
        load_json_object(Path("dashboard/device_block_map.json")),
    )

    assert [source.block for source in sources] == ["B North", "F", "Ca-Cc", "P"]
    assert [
        (
            source.upslope.device_name,
            source.upslope_soil.device_name,
            source.downslope.device_name,
            source.downslope_soil.device_name,
        )
        for source in sources
    ] == [
        ("EM500-CO2-915M-3", "SE01-LS-3", "EM500-CO2-915M-5", "SE0X-LS-4"),
        ("EM500-CO2-915M-4", "SE01-LS-4", "EM500-CO2-915M-7", "SE0X-LS-3"),
        ("EM500-CO2-915M-6", "SE0X-LS-2", "EM500-CO2-915M-2", "SE01-LS-1"),
        ("EM500-CO2-915M-1", "SE01-LS-2", "EM500-CO2-915M-8", "SE0X-LS-1"),
    ]


def test_corrected_series_fills_each_component_and_stops_after_an_unresolved_day() -> None:
    """Use KSTS visibly per missing component without understating later cumulative GDD."""

    days = [date(2026, 1, day) for day in range(1, 4)]
    series = build_corrected_gdd_series(
        days,
        source_components=(
            {days[0]: 20.0, days[2]: 30.0},
            {days[0]: 10.0, days[1]: 20.0, days[2]: 30.0},
        ),
        ksts_temperatures={days[1]: 15.0},
        source_label="EM500-CO2",
    )

    assert [point.mean_temperature_c for point in series.points] == [15.0, 17.5, 30.0]
    assert [point.cumulative_gdd_f for point in series.points] == [9.0, 22.5, 58.5]
    assert series.points[1].source == "EM500-CO2+KSTS"
    assert series.corrected_dates == ("2026-01-02",)
    assert series.unresolved_dates == ()

    incomplete_days = (*days, date(2026, 1, 4))
    incomplete = build_corrected_gdd_series(
        incomplete_days,
        source_components=({days[0]: 20.0, days[2]: 30.0},),
        ksts_temperatures={},
        source_label="EM500-CO2",
    )
    assert len(incomplete.points) == 1
    assert incomplete.unresolved_dates == ("2026-01-02", "2026-01-04")


def test_soil_ksts_fallback_uses_one_integer_offset_for_every_date() -> None:
    """Keep soil gap correction intentionally simple across blocks and seasons."""

    january_day = date(2026, 1, 1)
    july_day = date(2026, 7, 1)

    spec = ksts_fallback_spec("soil")

    assert spec.offset_c == 4
    assert spec.source_label == "KSTS-corrected(+4C)"
    assert build_ksts_fallback(
        {january_day: 10.0, july_day: 20.0},
        kind="soil",
    ) == {
        january_day: 14.0,
        july_day: 24.0,
    }


def test_co2_ksts_baseline_uses_the_shared_zero_degree_integer_offset() -> None:
    """Keep pre-sensor and later CO2 gap days on one explicit KSTS baseline."""

    day = date(2026, 3, 1)

    spec = ksts_fallback_spec("co2")

    assert spec.offset_c == 0
    assert spec.source_label == "KSTS-corrected(+0C)"
    assert build_ksts_fallback({day: 12.5}, kind="co2") == {day: 12.5}


def test_ksts_fallback_builders_share_finite_filtering() -> None:
    """Reject non-finite station values before applying either public offset."""

    valid_day = date(2026, 3, 1)
    invalid_day = date(2026, 3, 2)
    temperatures = {valid_day: 12.5, invalid_day: float("nan")}

    assert build_ksts_fallback(temperatures, kind="soil") == {valid_day: 16.5}
    assert build_ksts_fallback(temperatures, kind="co2") == {valid_day: 12.5}


def test_ksts_fallback_builder_rejects_unknown_kinds() -> None:
    """Fail closed before routing a new source through an arbitrary offset policy."""

    unsupported_kind: Any = "weather-station"

    with pytest.raises(ValueError, match="unsupported KSTS fallback kind: weather-station"):
        build_ksts_fallback({}, kind=unsupported_kind)


def test_corrected_series_rejects_boolean_temperature_components() -> None:
    """Treat booleans as missing measurements and use the finite fallback value."""

    day = date(2026, 3, 1)

    series = build_corrected_gdd_series(
        [day],
        source_components=({day: True},),
        ksts_temperatures={day: 12.5},
        source_label="EM500-CO2",
    )

    assert series.points[0].mean_temperature_c == 12.5
    assert series.points[0].source == "KSTS"


def test_co2_coverage_report_names_native_and_prestart_baseline_dates() -> None:
    """Make every sensor start and exact baseline-day interval operator-visible."""

    days = tuple(date(2026, 1, day) for day in range(1, 5))
    sources = (
        BlockGddSources(
            block="P",
            upslope=TemperatureDevice("up-id", "CO2-up", ("temperature",)),
            downslope=TemperatureDevice("down-id", "CO2-down", ("temperature",)),
            upslope_soil=TemperatureDevice("up-soil", "soil-up", ("soil",)),
            downslope_soil=TemperatureDevice("down-soil", "soil-down", ("soil",)),
        ),
    )
    coverage = build_co2_coverage_report(
        sources,
        {
            "up-id": {"temperature": {days[0]: 10.0, days[2]: 12.0}},
            "down-id": {"temperature": {days[2]: 10.0, days[3]: 12.0}},
        },
        start_date=days[0],
        end_date=days[-1],
    )

    assert coverage[0] == {
        "block": "P",
        "slope": "upslope",
        "device": "CO2-up",
        "deviceId": "up-id",
        "nativeDataStartDate": "2026-01-01",
        "nativeDataEndDate": "2026-01-03",
        "nativeDays": 2,
        "preStartBaselineStartDate": None,
        "preStartBaselineEndDate": None,
        "preStartBaselineDays": 0,
        "postStartGapFallbackDays": 2,
        "fallbackSource": "KSTS-corrected(+0C)",
        "fallbackOffsetC": 0,
    }
    assert coverage[1]["nativeDataStartDate"] == "2026-01-03"
    assert coverage[1]["preStartBaselineStartDate"] == "2026-01-01"
    assert coverage[1]["preStartBaselineEndDate"] == "2026-01-02"
    assert coverage[1]["preStartBaselineDays"] == 2
    assert coverage[1]["postStartGapFallbackDays"] == 0


def test_block_plan_writes_corrected_slope_block_and_four_probe_soil_fields() -> None:
    """Materialize each requested curve on its direct source or block anchor device."""

    days = (date(2026, 1, 1), date(2026, 1, 2))
    sources = (
        BlockGddSources(
            block="P",
            upslope=TemperatureDevice("up-id", "up", ("data_temperature",)),
            downslope=TemperatureDevice("down-id", "down", ("data_temperature",)),
            upslope_soil=TemperatureDevice(
                "up-soil-id",
                "SE01-up",
                ("data_temp_SOIL",),
            ),
            downslope_soil=TemperatureDevice(
                "down-soil-id",
                "SE0X-down",
                tuple(f"data_temp_SOIL{index}" for index in range(1, 5)),
            ),
        ),
    )
    daily_means = {
        "up-id": {"data_temperature": {days[0]: 20.0}},
        "down-id": {"data_temperature": {days[0]: 10.0, days[1]: 20.0}},
        "up-soil-id": {"data_temp_SOIL": {days[0]: 11.0, days[1]: 12.0}},
        "down-soil-id": {
            "data_temp_SOIL1": {days[0]: 10.0},
            "data_temp_SOIL2": {days[0]: 12.0, days[1]: 12.0},
            "data_temp_SOIL3": {days[0]: 14.0, days[1]: 14.0},
            "data_temp_SOIL4": {days[0]: 16.0, days[1]: 16.0},
        },
    }

    plan = build_block_gdd_plan(
        sources,
        days=days,
        daily_means=daily_means,
        ksts_temperatures={days[0]: 30.0, days[1]: 15.0},
    )

    up_latest = plan.records_by_device["up-id"][-1]["values"]
    assert up_latest[CUMULATIVE_GDD_KEY] == 27.0
    assert up_latest[TEMPERATURE_SOURCE_KEY] == "KSTS-corrected(+0C)"
    assert up_latest[BLOCK_CUMULATIVE_GDD_KEY] == 22.5
    assert up_latest[BLOCK_TEMPERATURE_SOURCE_KEY] == "EM500-CO2+KSTS-corrected(+0C)"
    up_soil_latest = plan.records_by_device["up-soil-id"][-1]["values"]
    assert up_soil_latest[SOIL_CUMULATIVE_GDD_KEY] == 5.4
    assert up_soil_latest[BLOCK_SOIL_CUMULATIVE_GDD_KEY] == 10.125
    soil_latest = plan.records_by_device["down-soil-id"][-1]["values"]
    assert soil_latest[SOIL_MEAN_TEMPERATURE_KEY] == 15.25
    assert soil_latest[SOIL_CUMULATIVE_GDD_KEY] == 14.85
    assert soil_latest[SOIL_TEMPERATURE_SOURCE_KEY] == "SE0X+KSTS-corrected(+4C)"

    report = build_block_gdd_report(
        sources,
        daily_means,
        {days[0]: 30.0, days[1]: 15.0},
        plan,
        start_date=days[0],
        end_date=days[-1],
        apply=False,
    )
    assert report["daysConsidered"] == 2
    assert report["blocks"] == [
        {
            "block": "P",
            "upslopeDevice": "up",
            "upslopeDeviceId": "up-id",
            "downslopeDevice": "down",
            "downslopeDeviceId": "down-id",
            "upslopeSoilDevice": "SE01-up",
            "upslopeSoilDeviceId": "up-soil-id",
            "downslopeSoilDevice": "SE0X-down",
            "downslopeSoilDeviceId": "down-soil-id",
        }
    ]
    assert report["series"]["P:block-air"]["records"] == 2
    assert report["writtenRecords"] == 0
    assert report["complete"] is False


def test_daily_aggregation_uses_local_dates_and_prefers_ksts_archive_summary() -> None:
    """Avoid UTC day drift and do not double-weight hourly rows beside NOAA daily means."""

    first = datetime(2026, 3, 8, 0, 30, tzinfo=TIMEZONE)
    second = datetime(2026, 3, 8, 23, 30, tzinfo=TIMEZONE)
    means = daily_means_from_rows(
        {
            "temperature": [
                {"ts": int(first.timestamp() * 1000), "value": "10"},
                {"ts": int(second.timestamp() * 1000), "value": "20"},
            ]
        },
        start_date=first.date(),
        end_date=first.date(),
    )
    assert means == {"temperature": {date(2026, 3, 8): 15.0}}

    archive = datetime(2026, 3, 8, 12, 1, tzinfo=TIMEZONE)
    hourly = datetime(2026, 3, 8, 13, 0, tzinfo=TIMEZONE)
    ksts = ksts_daily_means_from_rows(
        [
            {"ts": int(archive.timestamp() * 1000), "value": "11"},
            {"ts": int(hourly.timestamp() * 1000), "value": "30"},
        ],
        start_date=archive.date(),
        end_date=archive.date(),
    )
    assert ksts == {date(2026, 3, 8): 11.0}
