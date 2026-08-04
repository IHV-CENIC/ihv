"""Tests for missing-only Apogee SU-221 historical re-decoding."""

from __future__ import annotations

from typing import Any, cast

import pytest

from dashboard.thingsboard import apogee_uv_backfill as backfill
from dashboard.thingsboard.thingsboard_api import ThingsBoardSession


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
    assert backfill.parse_uv_w_m2(raw) == expected


def test_plan_missing_records_preserves_timestamp_and_skips_equal_value() -> None:
    records, invalid, present = backfill.plan_missing_records(
        [
            {"ts": 1000, "value": "00.0087 57\r8'W\r\n"},
            {"ts": 2000, "value": "0-0.0058 57\r8R6\r\n"},
            {"ts": 3000, "value": "invalid"},
        ],
        [{"ts": 1000, "value": 0.0087}],
    )

    assert records == [{"ts": 2000, "values": {backfill.TARGET_KEY: -0.0058}}]
    assert invalid == 1
    assert present == 1


def test_plan_missing_records_rejects_existing_value_conflict() -> None:
    with pytest.raises(ValueError, match="conflicts with raw packet at 1000"):
        backfill.plan_missing_records(
            [{"ts": 1000, "value": "00.0087 57\r8'W\r\n"}],
            [{"ts": 1000, "value": 99.0}],
        )


def test_backfill_writes_only_missing_records(monkeypatch: pytest.MonkeyPatch) -> None:
    written: list[list[dict[str, Any]]] = []
    monkeypatch.setattr(
        backfill,
        "fetch_timeseries_rows",
        lambda *_args, **_kwargs: {
            backfill.RAW_KEY: [
                {"ts": 1000, "value": "00.0087 57\r8'W\r\n"},
                {"ts": 2000, "value": "0-0.0058 57\r8R6\r\n"},
            ],
            backfill.TARGET_KEY: [{"ts": 1000, "value": 0.0087}],
        },
    )

    def fake_write(
        *_args: Any,
        batch: list[dict[str, Any]],
        **_kwargs: Any,
    ) -> tuple[int, None]:
        written.append(batch)
        return 0, None

    monkeypatch.setattr(backfill, "write_batch_with_retries", fake_write)

    report = backfill.backfill_apogee_uv(
        cast(ThingsBoardSession, object()),
        current_device_id="device-id",
        start_ts=1,
        end_ts=3000,
        chunk_ms=3000,
        write_batch_size=500,
        max_write_attempts=4,
        write_retry_delay_seconds=0,
        apply=True,
    )

    assert report["complete"] is True
    assert report["raw_rows"] == 2
    assert report["already_present_records"] == 1
    assert report["written_records"] == 1
    assert written == [[{"ts": 2000, "values": {backfill.TARGET_KEY: -0.0058}}]]
