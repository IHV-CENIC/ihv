"""Regression coverage for ATMOS replay ownership, planning, and retry behavior."""

from __future__ import annotations

from pathlib import Path
import sys
from urllib.error import HTTPError

import pytest

from dashboard.thingsboard import (
    atmos41_backfill,
    atmos41_legacy_reconciliation,
    atmos41_replay_planning,
    backfill_atmos41_telemetry,
    backfill_hybrid_gdd,
    thingsboard_telemetry_writes,
)
from dashboard.thingsboard.atmos41_legacy_reconciliation import matched_legacy_timestamps
from dashboard.thingsboard.atmos41_replay_planning import (
    BACKFILL_KEYS,
    missing_backfill_records,
    parse_atmos41_r0,
)
from dashboard.thingsboard.thingsboard_telemetry_writes import (
    write_batch_with_retries,
)


RAW_R0 = "0+1004.1+0.000+0+0+2.31+95.5+3.65+26.2+1.89+100.79+0.55+28.9+0.0-1.5+0-0.22+2."


def test_parse_atmos41_r0_keeps_the_replay_measurements() -> None:
    """Match the production JavaScript normalizer's field order and humidity scale."""

    assert parse_atmos41_r0(RAW_R0) == {
        "Solar": 1004.1,
        "atmos41Precipitation": 0.0,
        "Strikes": 0.0,
        "StrikeDistance": 0.0,
        "windSpeed": 2.31,
        "windDirection": 95.5,
        "gustWindSpeed": 3.65,
        "airTemperature": 26.2,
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


def test_parse_atmos41_r0_omits_sensor_error_codes() -> None:
    """Keep unavailable measurements out of the replay while decoding valid peers."""

    response = RAW_R0.replace("+26.2", "-9999")

    assert "airTemperature" not in parse_atmos41_r0(response)
    assert parse_atmos41_r0(response)["windSpeed"] == 2.31


def test_legacy_matching_does_not_use_a_nearby_duplicate_for_another_packet() -> None:
    """Count shifted and delayed values once without letting duplicates hide a real gap."""

    second_response = RAW_R0.replace("+1004.1", "+777.7")
    raw_rows = [
        {"ts": 10_000, "value": RAW_R0},
        {"ts": 40_000, "value": second_response},
    ]
    existing_payload = {
        "Solar": [
            {"ts": 10_200, "value": "1.0"},
            {"ts": 10_400, "value": "777.7"},
        ]
    }

    matched = matched_legacy_timestamps(raw_rows, existing_payload)

    assert matched["Solar"] == {10_000}


def test_legacy_matching_accepts_a_bounded_delayed_value_match() -> None:
    """Recognize a delayed write only when its decoded value identifies the source packet."""

    raw_rows = [{"ts": 10_000, "value": RAW_R0}]
    existing_payload = {"Solar": [{"ts": 40_000, "value": "1004.1"}]}

    matched = matched_legacy_timestamps(raw_rows, existing_payload)

    assert matched["Solar"] == {10_000}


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

    monkeypatch.setattr(thingsboard_telemetry_writes, "_session_request", fake_request)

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
        thingsboard_telemetry_writes,
        "_session_request",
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


def test_cli_delegates_replay_and_persists_progress(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Keep authentication and durable-report policy in the thin package command."""

    session = object()
    report_path = tmp_path / "atmos41-report.json"
    writes: list[tuple[Path, dict[str, object], bool]] = []
    replay_args: dict[str, object] = {}

    monkeypatch.setattr(
        backfill_atmos41_telemetry,
        "load_authenticated_session",
        lambda _path: session,
    )
    monkeypatch.setattr(
        backfill_atmos41_telemetry._atmos41_backfill,
        "first_raw_timestamp",
        lambda _session: 1000,
    )

    def fake_backfill(replay_session: object, **kwargs: object) -> dict[str, object]:
        replay_args.update(kwargs)
        assert replay_session is session
        callback = kwargs["report_callback"]
        assert callable(callback)
        callback({"complete": False, "failure": None})
        return {"complete": True, "failure": None}

    monkeypatch.setattr(
        backfill_atmos41_telemetry._atmos41_backfill,
        "backfill_atmos41",
        fake_backfill,
    )
    monkeypatch.setattr(
        backfill_atmos41_telemetry,
        "write_json",
        lambda path, payload, *, create_parents=False: writes.append(
            (path, payload, create_parents)
        ),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "backfill_atmos41_telemetry",
            "--end-ts",
            "2000",
            "--chunk-hours",
            "2",
            "--write-batch-size",
            "25",
            "--apply",
            "--max-write-attempts",
            "3",
            "--write-retry-delay-seconds",
            "1.5",
            "--report",
            str(report_path),
        ],
    )

    assert backfill_atmos41_telemetry.main() == 0
    assert replay_args == {
        "start_ts": 1000,
        "end_ts": 2000,
        "chunk_ms": 7_200_000,
        "write_batch_size": 25,
        "max_write_attempts": 3,
        "write_retry_delay_seconds": 1.5,
        "apply": True,
        "report_callback": replay_args["report_callback"],
    }
    assert writes == [
        (report_path, {"complete": False, "failure": None}, True),
        (report_path, {"complete": True, "failure": None}, True),
    ]


def test_cli_keeps_replay_implementation_out_of_the_entrypoint() -> None:
    """Prevent the command module from regaining packet, transport, or retry ownership."""

    cli_source = Path(backfill_atmos41_telemetry.__file__).read_text(encoding="utf-8")
    assert not hasattr(backfill_atmos41_telemetry, "parse_atmos41_r0")
    assert not hasattr(backfill_atmos41_telemetry, "write_batch_with_retries")
    assert "session_request" not in cli_source
    assert "def backfill_atmos41(" not in cli_source


def test_replay_hotspot_keeps_direct_owner_surfaces() -> None:
    """Keep replay ownership direct and completed temperature-repair sources retired."""

    assert atmos41_backfill.__all__ == [
        "backfill_atmos41",
        "first_raw_timestamp",
    ]
    for retired_export in (
        "BACKFILL_KEYS",
        "DEVICE_ID",
        "audit_air_temperature_history",
        "audit_air_temperature_rows",
        "batches",
        "chunk_ranges",
        "existing_timestamps",
        "fetch_timeseries",
        "matched_legacy_timestamps",
        "missing_backfill_records",
        "parse_atmos41_r0",
        "timeseries_path",
        "write_batch_with_retries",
    ):
        assert not hasattr(atmos41_backfill, retired_export)

    assert "matched_legacy_timestamps" not in atmos41_replay_planning.__all__
    assert not hasattr(atmos41_replay_planning, "matched_legacy_timestamps")
    assert atmos41_legacy_reconciliation.__all__ == [
        "LEGACY_DELAY_TOLERANCE_MS",
        "matched_legacy_timestamps",
    ]
    assert "parse_atmos41_r0" in atmos41_replay_planning.__all__
    assert thingsboard_telemetry_writes.__all__ == ["write_batch_with_retries"]
    assert not hasattr(thingsboard_telemetry_writes, "batches")
    assert not hasattr(backfill_hybrid_gdd, "write_batch_with_retries")

    source_directory = Path(__file__).resolve().parents[1] / "dashboard/thingsboard"
    retired_sources = (
        "atmos41_temperature_audit.py",
        "atmos41_temperature_correction.py",
        "atmos41_temperature_correction_execution.py",
        "atmos41_temperature_correction_planning.py",
        "atmos41_temperature_matching.py",
        "audit_atmos41_temperature.py",
        "correct_atmos41_temperature.py",
    )
    assert all(not (source_directory / name).exists() for name in retired_sources)
