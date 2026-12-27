"""Contracts for the watchdog check of the backup Mac's media-landing state."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Any

import pytest

from storage.scripts.mac_watchdog import watchdog_media_landing, watchdog_state_checks
from storage.scripts.mac_watchdog.watchdog_contracts import WatchdogConfig
from tests.support.mac_watchdog_test_support import watchdog_config


NOW = datetime(2026, 12, 14, 20, 0, tzinfo=timezone.utc)
NVME = "/Volumes/ihv-cenic-nvme/IHV-UPLOAD"
EXTERNAL = "/Volumes/ihv-studio-ext/IHV-UPLOAD"


def _ago(**delta: float) -> str:
    return (NOW - timedelta(**delta)).isoformat()


def _held_by(operation: str) -> str:
    return f"local media-tree lock is held by {operation} pid=4242 since={_ago(hours=1)}"


def _check(tmp_path: Path, **state: Any) -> Any:
    """Write one landing state over healthy defaults and run the check at ``NOW``."""

    config = watchdog_config(tmp_path)
    payload = {
        "version": 1,
        "status": "ok",
        "reason": "",
        "last_success_at": _ago(minutes=5),
        "trees_walked_at": {NVME: _ago(minutes=5), EXTERNAL: _ago(minutes=30)},
        "landed_files": 2,
        "pending_files": 0,
        **state,
    }
    config.media_landing_state_file.write_text(json.dumps(payload), encoding="utf-8")
    return watchdog_media_landing.media_landing_check(config, now=NOW)


def test_missing_state_passes_before_the_agent_is_installed(tmp_path: Path) -> None:
    """Pass and say so when the landing agent has not written state."""

    result = watchdog_media_landing.media_landing_check(watchdog_config(tmp_path), now=NOW)

    assert (result.name, result.ok) == ("media-landing", True)
    assert result.details == {"state_recorded": False}


def test_recent_success_and_walks_pass_with_their_ages(tmp_path: Path) -> None:
    """Report the last-success age and each tree's walk age on a healthy state."""

    result = _check(tmp_path)

    assert result.ok
    assert "last success 300s ago" in result.summary
    assert "stalest tree walk 1800s ago" in result.summary
    assert result.details["tree_walk_age_seconds"] == {NVME: 300.0, EXTERNAL: 1800.0}
    assert result.details["lock_holder"] is None


def test_one_failing_run_alerts_with_its_reason(tmp_path: Path) -> None:
    """Alert on the first failing run, even when the last success is recent."""

    result = _check(tmp_path, status="failing", reason="rclone copy failed: exit 7")

    assert not result.ok
    assert result.summary == "media landing failed: rclone copy failed: exit 7"


def test_unknown_status_alerts(tmp_path: Path) -> None:
    """Alert on a status that the landing agent does not write."""

    result = _check(tmp_path, status="running")

    assert not result.ok
    assert "unsupported status 'running'" in result.summary


def test_no_successful_run_alerts(tmp_path: Path) -> None:
    """Alert when the agent has written state but no run has succeeded."""

    result = _check(
        tmp_path, status="skipped", reason=_held_by("ihv-upload-bisync"), last_success_at=""
    )

    assert not result.ok
    assert result.summary == (
        "media landing has no successful run yet while ihv-upload-bisync holds the lock"
    )


@pytest.mark.parametrize(
    ("status", "reason"),
    [("ok", ""), ("skipped", _held_by("ihv-upload-bisync"))],
)
def test_success_older_than_an_hour_alerts(tmp_path: Path, status: str, reason: str) -> None:
    """Alert after 60 minutes without a success, also while bisync holds the lock."""

    passing = _check(tmp_path, status=status, reason=reason, last_success_at=_ago(minutes=59))
    failing = _check(tmp_path, status=status, reason=reason, last_success_at=_ago(minutes=61))

    assert passing.ok
    assert not failing.ok
    assert "last succeeded 3660s ago (limit 3600s)" in failing.summary


def test_skip_behind_the_nightly_gets_the_nightly_deadline(tmp_path: Path) -> None:
    """Allow both ages up to the nightly's own deadline while the nightly holds the lock."""

    behind_nightly = {"status": "skipped", "reason": _held_by("nightly-upload")}
    stale_walks = {NVME: _ago(hours=5), EXTERNAL: _ago(hours=6)}

    waiting = _check(
        tmp_path, **behind_nightly, last_success_at=_ago(hours=5), trees_walked_at=stale_walks
    )
    overdue = _check(tmp_path, **behind_nightly, last_success_at=_ago(hours=37))

    assert waiting.ok, waiting.summary
    assert waiting.details["lock_holder"] == "nightly-upload"
    assert waiting.summary.endswith("while nightly-upload holds the lock")
    assert not overdue.ok
    assert "limit 129600s" in overdue.summary


def _audit(tmp_path: Path, **state: Any) -> None:
    """Write a checksum-audit state over a run that began 11 hours before ``NOW``."""

    payload = {"status": "running", "pid": 4343, "run_started_at": _ago(hours=11), **state}
    watchdog_config(tmp_path).checksum_audit_state_file.write_text(
        json.dumps(payload), encoding="utf-8"
    )


def test_running_checksum_audit_adds_its_grace_to_both_limits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Allow a slow walk of the external disk while the audit reads it, up to the grace."""

    monkeypatch.setattr(watchdog_state_checks, "pid_is_alive", lambda pid: pid == 4343)
    _audit(tmp_path)
    slow_walk = {NVME: _ago(hours=4, minutes=50), EXTERNAL: _ago(hours=4, minutes=50)}

    waiting = _check(tmp_path, last_success_at=_ago(minutes=170), trees_walked_at=slow_walk)
    overdue = _check(tmp_path, last_success_at=_ago(minutes=181))
    stale_walk = _check(
        tmp_path, trees_walked_at={NVME: _ago(minutes=5), EXTERNAL: _ago(hours=6)}
    )

    assert waiting.ok, waiting.summary
    assert waiting.summary.endswith("during the checksum audit")
    assert waiting.details["checksum_audit_running"] is True
    assert not overdue.ok
    assert overdue.summary == (
        "media landing last succeeded 10860s ago (limit 10800s) during the checksum audit"
    )
    assert not stale_walk.ok
    assert "(limit 18000s) during the checksum audit" in stale_walk.summary


@pytest.mark.parametrize(
    "audit",
    [
        {"status": "ok"},
        {"pid": 9999},
        {"run_started_at": _ago(hours=73)},
        {"run_started_at": "not a time"},
    ],
    ids=["finished", "dead-process", "past-run-deadline", "invalid-start"],
)
def test_no_grace_without_a_live_audit_in_its_deadline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, audit: dict[str, Any]
) -> None:
    """Keep the 60-minute limit when the audit has ended, died, stalled, or is unreadable."""

    monkeypatch.setattr(watchdog_state_checks, "pid_is_alive", lambda pid: pid == 4343)
    _audit(tmp_path, **audit)

    result = _check(tmp_path, last_success_at=_ago(minutes=61))

    assert not result.ok
    assert result.summary == "media landing last succeeded 3660s ago (limit 3600s)"
    assert result.details["checksum_audit_running"] is False


def test_stale_or_missing_tree_walk_alerts(tmp_path: Path) -> None:
    """Alert when a tree has not had a complete walk for 3 hours, or never had one."""

    stale = _check(tmp_path, trees_walked_at={NVME: _ago(minutes=5), EXTERNAL: _ago(hours=4)})
    missing = _check(tmp_path, trees_walked_at={})

    assert not stale.ok
    assert stale.summary == ("media landing walked its stalest tree 14400s ago (limit 10800s)")
    assert not missing.ok
    assert missing.summary == "media landing has no complete tree walk yet"


def test_invalid_timestamp_alerts(tmp_path: Path) -> None:
    """Alert when the state carries a timestamp without a timezone."""

    result = _check(tmp_path, last_success_at="2026-12-14T19:00:00")

    assert not result.ok
    assert "invalid timestamp" in result.summary


def test_config_reads_the_landing_limits_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Default to 1 hour, 3 hours, and a 2-hour audit grace, and accept overrides."""

    monkeypatch.setenv("IHV_ARCHIVE_HEARTBEAT_TOKEN", "heartbeat-secret")
    monkeypatch.delenv("IHV_MEDIA_LANDING_MAX_AGE_SECONDS", raising=False)
    monkeypatch.setenv("IHV_MEDIA_LANDING_WALK_MAX_AGE_SECONDS", "7200")
    monkeypatch.delenv("IHV_MEDIA_LANDING_AUDIT_GRACE_SECONDS", raising=False)

    config = WatchdogConfig.from_environment()

    assert config.media_landing_max_age_seconds == 3_600
    assert config.media_landing_walk_max_age_seconds == 7_200
    assert config.media_landing_audit_grace_seconds == 7_200
    assert config.media_landing_state_file.name == "media-landing-state.json"
