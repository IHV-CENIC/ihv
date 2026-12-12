"""Readback and report regressions for the KSTS daily-summary gap backfill."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from sensors.thingsboard.gdd import backfill_ksts_daily_summary_gaps as command
from sensors.thingsboard.gdd.daily_contract import AIR_TEMPERATURE_KEY
from sensors.thingsboard.gdd.ksts_daily_summary_gaps import SOURCE_KEY


def _record(timestamp_ms: int, temperature: float, source: str = "ncei") -> dict[str, Any]:
    """Build one gap record carrying a temperature and its provenance."""

    return {
        "ts": timestamp_ms,
        "values": {AIR_TEMPERATURE_KEY: temperature, SOURCE_KEY: source},
    }


def _stored(
    timestamp_ms: int, temperature: Any, source: Any
) -> dict[str, list[dict[str, Any]]]:
    """Build the read-back rows ThingsBoard would return."""

    return {
        AIR_TEMPERATURE_KEY: [{"ts": timestamp_ms, "value": temperature}],
        SOURCE_KEY: [{"ts": timestamp_ms, "value": source}],
    }


@pytest.fixture
def readback(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Replace the day bounds and telemetry read with fixed answers."""

    state: dict[str, Any] = {"rows": {}}
    monkeypatch.setattr(command, "local_day_bounds", lambda _day: (0, 1))
    monkeypatch.setattr(command, "fetch_timeseries_rows", lambda *_a, **_k: state["rows"])
    return state


def _verify(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Run the readback check over one record set."""

    return command._readback_mismatches(
        None,
        records=records,
        start_date=date(2026, 1, 1),
        end_date=date(2026, 9, 1),
    )


def test_value_matches_compares_numbers_numerically_and_text_exactly() -> None:
    """Accept a numeric string for a temperature and require an exact provenance match."""

    assert command._value_matches(12.5, "12.5") is True
    assert command._value_matches(12.5, "12.50") is True
    assert command._value_matches(12.5, 12.5) is True
    assert command._value_matches(12.5, "warm") is False
    assert command._value_matches(12.5, None) is False
    assert command._value_matches("ncei", "ncei") is True
    assert command._value_matches("ncei", "NCEI") is False
    assert command._value_matches("ncei", None) is False


def test_readback_accepts_an_exact_write(readback) -> None:
    """Report no mismatch when every written value came back unchanged."""
    readback["rows"] = _stored(1_000, "12.5", "ncei")

    assert _verify([_record(1_000, 12.5)]) == []


def test_readback_reports_each_disagreeing_value(readback) -> None:
    """Name the key, timestamp, and both values for every value that differs."""
    readback["rows"] = _stored(1_000, "9.9", "manual")

    mismatches = _verify([_record(1_000, 12.5)])

    assert mismatches == [
        {
            "key": AIR_TEMPERATURE_KEY,
            "ts": 1_000,
            "expected": 12.5,
            "actual": "9.9",
        },
        {"key": SOURCE_KEY, "ts": 1_000, "expected": "ncei", "actual": "manual"},
    ]


def test_readback_treats_a_missing_key_as_a_mismatch(readback) -> None:
    """Never report a value as verified when the read-back does not hold it."""
    readback["rows"] = {}

    mismatches = _verify([_record(1_000, 12.5)])

    assert [item["actual"] for item in mismatches] == [None, None]


def test_readback_skips_the_query_when_nothing_was_written(monkeypatch) -> None:
    """Avoid a telemetry read for a run that wrote no gap records."""
    monkeypatch.setattr(
        command,
        "fetch_timeseries_rows",
        lambda *_a, **_k: pytest.fail("no readback is needed"),
    )

    assert _verify([]) == []


def test_gap_report_is_credential_free_and_marks_the_dates_it_would_fill() -> None:
    """Render one date per gap record without carrying any session material."""
    report = command._gap_report(
        [{"a": 1}, {"b": 2}],
        [_record(1_767_243_600_000, 12.5)],
        start_date=date(2026, 1, 1),
        end_date=date(2026, 9, 1),
        known_dates={date(2026, 1, 2)},
        apply=False,
    )

    assert report["deviceId"] == command.KSTS_DEVICE_ID
    assert report["sourceRecords"] == 2
    assert report["knownDatesBefore"] == 1
    assert report["apply"] is False
    assert report["written"] == 0
    assert report["readbackMismatches"] is None
    assert report["complete"] is False
    assert len(report["gapRecords"]) == 1
    assert report["gapRecords"][0][SOURCE_KEY] == "ncei"


def test_apply_persists_the_report_before_a_readback_failure_raises(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Write the disagreeing values to the report file, then stop the run."""
    report_path = tmp_path / "ksts.json"
    report = {"written": 0, "readbackMismatches": None}
    monkeypatch.setattr(command, "upload_telemetry", lambda **_kwargs: 1)
    monkeypatch.setattr(
        command._reference_device, "access_token", lambda *_a, **_k: "device-token"
    )
    monkeypatch.setattr(
        command,
        "_readback_mismatches",
        lambda *_a, **_k: [{"key": AIR_TEMPERATURE_KEY, "ts": 1, "expected": 1, "actual": 2}],
    )

    with pytest.raises(RuntimeError, match="readback verification failed"):
        command._apply_gap_records(
            type("_Session", (), {"base_url": "https://tb.example"})(),
            [_record(1_000, 12.5)],
            report,
            report_path,
            start_date=date(2026, 1, 1),
            end_date=date(2026, 9, 1),
        )

    persisted = json.loads(report_path.read_text(encoding="utf-8"))
    assert persisted["written"] == 1
    assert persisted["readbackMismatches"] == 1
    assert persisted["failure"]["reason"] == "readback-mismatch"
