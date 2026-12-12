"""Tests for missing-only Apogee SU-221 historical re-decoding."""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

import pytest

from sensors.thingsboard.apogee_uv import replay_execution
from sensors.thingsboard.apogee_uv import records
from sensors.thingsboard.apogee_uv import replay_sources
from sensors.thingsboard.apogee_uv import backfill as command
from sensors.thingsboard import thingsboard_telemetry_writes as telemetry_writes
from sensors.thingsboard.thingsboard_transport import ThingsBoardSession


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("027.7248 57\r8&c\r\n", 27.7248),
        ("0-0.0058 57\r8R6\r\n", -0.0058),
        ("0+30.0\r\n", 30.0),
        ("not-an-sdi-response", None),
    ],
)
def test_parse_uv_w_m2_removes_one_character_address(
    raw: str,
    expected: float | None,
) -> None:
    """Strip the leading sensor address before it reads the irradiance value."""

    assert records.parse_uv_w_m2(raw) == expected


def test_plan_missing_records_preserves_timestamp_and_skips_equal_value() -> None:
    """Plan only the missing timestamps, and count invalid and already-present rows."""

    planned, invalid, present = records.plan_missing_records(
        [
            {"ts": 1000, "value": "00.0087 57\r8'W\r\n"},
            {"ts": 2000, "value": "0-0.0058 57\r8R6\r\n"},
            {"ts": 3000, "value": "invalid"},
        ],
        [{"ts": 1000, "value": 0.0087}],
    )

    assert planned == [{"ts": 2000, "values": {records.TARGET_KEY: -0.0058}}]
    assert invalid == 1
    assert present == 1


def test_plan_missing_records_rejects_existing_value_conflict() -> None:
    """Raise when a stored value disagrees with the raw packet at the same timestamp."""

    with pytest.raises(ValueError, match="conflicts with raw packet at 1000"):
        records.plan_missing_records(
            [{"ts": 1000, "value": "00.0087 57\r8'W\r\n"}],
            [{"ts": 1000, "value": 99.0}],
        )


def test_backfill_writes_only_missing_records(monkeypatch: pytest.MonkeyPatch) -> None:
    """Write only the records that are absent from the target key."""

    written: list[list[dict[str, Any]]] = []
    monkeypatch.setattr(
        replay_sources,
        "fetch_timeseries_rows",
        lambda *_args, **_kwargs: {
            records.RAW_KEY: [
                {"ts": 1000, "value": "00.0087 57\r8'W\r\n"},
                {"ts": 2000, "value": "0-0.0058 57\r8R6\r\n"},
            ],
            records.TARGET_KEY: [{"ts": 1000, "value": 0.0087}],
        },
    )

    def fake_write(
        _session: Any,
        _device_id: str,
        batch: list[dict[str, Any]],
        **_kwargs: Any,
    ) -> tuple[int, None]:
        written.append(batch)
        return 0, None

    monkeypatch.setattr(telemetry_writes, "write_device_batch", fake_write)

    report = replay_execution.backfill_apogee_uv(
        cast(ThingsBoardSession, object()),
        current_device_id="device-id",
        start_ts=1,
        end_ts=3000,
        settings=replay_execution.ApogeeBackfillSettings(
            chunk_ms=3000,
            write_batch_size=500,
            max_write_attempts=4,
            write_retry_delay_seconds=0,
            apply=True,
        ),
    )

    assert report["complete"] is True
    assert report["raw_rows"] == 2
    assert report["already_present_records"] == 1
    assert report["written_records"] == 1
    assert written == [[{"ts": 2000, "values": {records.TARGET_KEY: -0.0058}}]]


def test_backfill_failure_retains_planned_chunk_and_retry_evidence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Checkpoint planned counts and retries when the chunk write fails."""

    monkeypatch.setattr(
        replay_sources,
        "fetch_timeseries_rows",
        lambda *_args, **_kwargs: {
            records.RAW_KEY: [{"ts": 1000, "value": "00.0087 57\r8'W\r\n"}],
            records.TARGET_KEY: [],
        },
    )
    monkeypatch.setattr(
        telemetry_writes,
        "write_device_batch",
        lambda *_args, **_kwargs: (2, "write rejected"),
    )

    report = replay_execution.backfill_apogee_uv(
        cast(ThingsBoardSession, object()),
        current_device_id="device-id",
        start_ts=1,
        end_ts=3000,
        settings=replay_execution.ApogeeBackfillSettings(
            chunk_ms=3000,
            write_batch_size=500,
            max_write_attempts=4,
            write_retry_delay_seconds=0,
            apply=True,
        ),
    )

    assert report["chunks"] == 1
    assert report["records_needing_backfill"] == 1
    assert report["write_retries"] == 2
    assert report["written_records"] == 0
    assert report["failed_chunk_start_ts"] == 1
    assert report["failed_chunk_end_ts"] == 3000
    assert report["failure"] == "RuntimeError: write rejected"
    assert report["complete"] is False


def test_apogee_replay_uses_direct_record_source_and_runtime_owners() -> None:
    """Keep acquisition and pure planning out of write/checkpoint orchestration."""

    runtime_source = Path(replay_execution.__file__).read_text(encoding="utf-8")
    source_owner = Path(replay_sources.__file__).read_text(encoding="utf-8")
    command_source = Path(command.__file__).read_text(encoding="utf-8")

    assert replay_execution.__all__ == [
        "ApogeeBackfillSettings",
        "backfill_apogee_uv",
    ]
    assert replay_sources.__all__ == [
        "ApogeeReplayChunkPlan",
        "first_raw_timestamp",
        "plan_replay_chunk",
        "resolve_device_id",
    ]
    assert "def parse_uv_w_m2(" not in runtime_source
    assert "def plan_missing_records(" not in runtime_source
    assert "def plan_replay_chunk(" not in runtime_source
    assert "apogee_uv_records.plan_missing_records(" in source_owner
    assert "from sensors.thingsboard.apogee_uv.replay_sources import (" in command_source
    assert "settings: ApogeeBackfillSettings" in runtime_source
    assert "settings=ApogeeBackfillSettings(" in command_source
