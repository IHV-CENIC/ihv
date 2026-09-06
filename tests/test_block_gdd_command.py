"""Failure-path and persistence regressions for the block GDD backfill command."""

from __future__ import annotations

from datetime import date
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from dashboard.thingsboard import backfill_block_gdd as command


def _plan(records_by_device: dict[str, list[dict[str, Any]]]) -> SimpleNamespace:
    """Build one plan carrying only the fields the command reads."""

    return SimpleNamespace(records_by_device=records_by_device, series={})


def _report() -> dict[str, Any]:
    """Build one in-progress report with the counters the command increments."""

    return {"writtenDevices": 0, "writtenRecords": 0}


def test_failure_persists_the_report_before_it_raises(tmp_path: Path) -> None:
    """Write the reason to the report file so an operator can read why it stopped."""
    report_path = tmp_path / "gdd.json"
    report = _report()

    with pytest.raises(RuntimeError, match="stopped for a reason"):
        command._fail(
            report,
            report_path,
            failure={"reason": "unresolved-source-days"},
            message="stopped for a reason",
        )

    persisted = json.loads(report_path.read_text(encoding="utf-8"))
    assert persisted["failure"] == {"reason": "unresolved-source-days"}
    assert report["failure"] == {"reason": "unresolved-source-days"}


def test_failure_without_a_report_path_still_raises(tmp_path: Path) -> None:
    """Keep a plan-only run failing loudly even though it persists nothing."""
    report = _report()

    with pytest.raises(RuntimeError, match="no destination"):
        command._fail(report, None, failure={"reason": "x"}, message="no destination")

    assert list(tmp_path.iterdir()) == []


def test_write_plan_records_counts_each_device_and_persists_progress(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Persist after every device, so an interrupted run records what already landed."""
    report_path = tmp_path / "gdd.json"
    report = _report()
    snapshots: list[tuple[int, int]] = []

    monkeypatch.setattr(
        command,
        "write_batch_with_retries",
        lambda *_args, **_kwargs: (0, None),
    )
    original_persist = command._persist_report

    def recording_persist(path: Path | None, payload: dict[str, Any]) -> None:
        """Record the counters at each persistence point."""
        snapshots.append((payload["writtenDevices"], payload["writtenRecords"]))
        original_persist(path, payload)

    monkeypatch.setattr(command, "_persist_report", recording_persist)

    command._write_plan_records(
        "session",
        _plan({"tb-1": [{"ts": 1}, {"ts": 2}], "tb-2": [{"ts": 3}]}),
        report,
        report_path,
    )

    assert snapshots == [(1, 2), (2, 3)]
    assert report["writtenDevices"] == 2
    assert report["writtenRecords"] == 3
    assert json.loads(report_path.read_text(encoding="utf-8"))["writtenRecords"] == 3


def test_write_plan_records_stops_at_the_first_failing_device(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Name the device and its retries, and never count it as written."""
    report_path = tmp_path / "gdd.json"
    report = _report()

    monkeypatch.setattr(
        command,
        "write_batch_with_retries",
        lambda *_args, **_kwargs: (2, {"status": 503}),
    )

    with pytest.raises(RuntimeError, match="Block GDD write failed for tb-1"):
        command._write_plan_records(
            "session", _plan({"tb-1": [{"ts": 1}]}), report, report_path
        )

    persisted = json.loads(report_path.read_text(encoding="utf-8"))
    assert persisted["failure"] == {
        "reason": "telemetry-write-failed",
        "deviceId": "tb-1",
        "retries": 2,
        "error": {"status": 503},
    }
    assert persisted["writtenDevices"] == 0


def test_verify_written_plan_accepts_an_exact_readback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Record a zero mismatch count and leave the report without a failure."""
    report = _report()
    monkeypatch.setattr(command, "verify_plan_readback", lambda *_a, **_k: [])

    command._verify_written_plan(
        "session",
        _plan({}),
        report,
        tmp_path / "gdd.json",
        start_date=date(2026, 1, 1),
        end_date=date(2026, 9, 1),
    )

    assert report["readbackMismatches"] == 0
    assert "failure" not in report


def test_verify_written_plan_refuses_a_disagreeing_readback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Bound the recorded examples and stop before the run reports success."""
    report_path = tmp_path / "gdd.json"
    report = _report()
    mismatches = [{"day": index} for index in range(25)]
    monkeypatch.setattr(command, "verify_plan_readback", lambda *_a, **_k: mismatches)

    with pytest.raises(RuntimeError, match="found 25 mismatches"):
        command._verify_written_plan(
            "session",
            _plan({}),
            report,
            report_path,
            start_date=date(2026, 1, 1),
            end_date=date(2026, 9, 1),
        )

    persisted = json.loads(report_path.read_text(encoding="utf-8"))
    assert persisted["readbackMismatches"] == 25
    assert len(persisted["failure"]["examples"]) == 20
