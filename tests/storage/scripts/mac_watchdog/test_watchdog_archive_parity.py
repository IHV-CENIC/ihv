"""Contracts for the watchdog check of the weekly archive parity job."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Any

import pytest

from storage.scripts.mac_watchdog import watchdog_archive_parity
from tests.support.mac_watchdog_test_support import watchdog_config


NOW = datetime(2026, 12, 30, 14, 0, tzinfo=timezone.utc)


def _ago(**delta: float) -> str:
    return (NOW - timedelta(**delta)).isoformat()


def _check(tmp_path: Path, **state: Any) -> Any:
    """Write one parity state over a clean run and run the check at ``NOW``."""

    config = watchdog_config(tmp_path)
    payload = {
        "version": 1,
        "started_at": _ago(hours=2),
        "finished_at": _ago(hours=1),
        "dry_run": False,
        "error": "",
        "copied_count": 0,
        "copied": [],
        "missing_captures": 0,
        "missing_others": 3,
        "size_differs": 0,
        "ledger_skipped": 0,
        **state,
    }
    config.archive_parity_state_file.write_text(json.dumps(payload), encoding="utf-8")
    return watchdog_archive_parity.archive_parity_check(config, now=NOW)


def test_missing_state_passes_before_the_job_is_installed(tmp_path: Path) -> None:
    """Pass and say so when the parity job has not written state."""

    result = watchdog_archive_parity.archive_parity_check(watchdog_config(tmp_path), now=NOW)

    assert result.ok
    assert result.details == {"state_recorded": False}


def test_a_clean_run_and_an_old_copy_pass(tmp_path: Path) -> None:
    """A recent run that copied nothing passes, and so does a copy older than a day."""

    clean = _check(tmp_path)
    old_copy = _check(
        tmp_path, finished_at=_ago(days=2), copied_count=1, copied=["/v/IHV-UPLOAD/a.mp4"]
    )

    assert clean.ok, clean.summary
    assert clean.summary == (
        "the archive drive holds every S3 capture; 3 other S3-only object(s)"
    )
    assert old_copy.ok, old_copy.summary


@pytest.mark.parametrize(
    ("state", "summary"),
    [
        ({"error": "28 captures exceed the limits"}, "archive parity stopped: 28 captures"),
        ({"finished_at": _ago(days=9)}, "no finished archive parity run for 9.0 days"),
        ({"finished_at": ""}, "no finished archive parity run for an unknown time"),
        (
            {"copied_count": 2, "copied": ["/v/IHV-UPLOAD/a.mp4", "/v/IHV-UPLOAD/b.mp4"]},
            "copied 2 capture(s) that the archive drive lacked, first /v/IHV-UPLOAD/a.mp4",
        ),
        ({"failed_checks": 1}, "1 staged capture(s) failed the S3 check"),
        ({"staged_unplaced": 2}, "2 staged capture(s) were not placed"),
        (
            {
                "dry_run": True,
                "missing_captures": 3,
                "missing_captures_listed": ["IHV_UPLOAD/a/b.lrv"],
            },
            "a dry run found 3 S3 capture(s) that the archive drive lacks, first "
            "IHV_UPLOAD/a/b.lrv",
        ),
        ({"finished_at": "not a time"}, "invalid timestamp"),
    ],
)
def test_stopped_stale_copying_or_leftover_runs_fail(
    tmp_path: Path, state: dict[str, Any], summary: str
) -> None:
    """A stopped or stale run, a copy, a leftover, a dry-run gap, or a bad time fails."""

    result = _check(tmp_path, **state)

    assert not result.ok
    assert summary in result.summary
