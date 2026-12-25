"""Contracts for the watchdog check of the IHV-UPLOAD bisync and its hold guard."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Any

import pytest

from storage.scripts.mac_watchdog import watchdog_upload_bisync
from tests.support.mac_watchdog_test_support import watchdog_config


NOW = datetime(2026, 12, 25, 6, 0, tzinfo=timezone.utc)


def _ago(**delta: float) -> str:
    return (NOW - timedelta(**delta)).isoformat()


def _check(tmp_path: Path, **state: Any) -> Any:
    """Write one guard state over a healthy run and run the check at ``NOW``."""

    config = watchdog_config(tmp_path)
    payload = {
        "version": 1,
        "run_stamp": "20261225T054500Z",
        "finished_at": _ago(minutes=10),
        "bisync_status": 0,
        "held_count": 2,
        "reasons": {"reconcile": 2},
        "restored_count": 0,
        "restored": [],
        "error": "",
        "last_restore_at": "",
        "last_restored": [],
        **state,
    }
    config.upload_bisync_state_file.write_text(json.dumps(payload), encoding="utf-8")
    return watchdog_upload_bisync.upload_bisync_check(config, now=NOW)


def test_missing_state_passes_before_the_guard_is_installed(tmp_path: Path) -> None:
    """Pass and say so when the bisync guard has not written state."""

    result = watchdog_upload_bisync.upload_bisync_check(watchdog_config(tmp_path), now=NOW)

    assert result.ok
    assert result.details == {"state_recorded": False}


def test_a_recent_run_with_reasons_for_each_held_file_passes(tmp_path: Path) -> None:
    """A recent run whose held files all had a reason passes, also after an old restore."""

    result = _check(tmp_path, last_restore_at=_ago(hours=7), last_restored=["/t/a.mp4"])

    assert result.ok, result.summary
    assert result.summary == "last run held 2 file(s), all with a reason"


@pytest.mark.parametrize(
    ("state", "summary"),
    [
        ({"bisync_status": 7}, "bisync exited 7"),
        ({"error": "rclone lsjson x exited 1"}, "the hold guard could not finish"),
        ({"finished_at": _ago(hours=25)}, "no finished bisync run for 25.0 h"),
        ({"finished_at": ""}, "no finished bisync run"),
        (
            {"last_restore_at": _ago(hours=1), "last_restored": ["/t/a.mp4"]},
            "put back held file(s) without a reason, first /t/a.mp4",
        ),
        ({"finished_at": "not a time"}, "invalid timestamp"),
    ],
)
def test_failed_stale_or_restoring_runs_fail(
    tmp_path: Path, state: dict[str, Any], summary: str
) -> None:
    """A failed or stale run, a guard error, a bad time, or a recent restore fails."""

    result = _check(tmp_path, **state)

    assert not result.ok
    assert summary in result.summary
