"""Contracts for the watchdog check of the backup Mac's one-way Nextcloud push state."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
from typing import Any

import pytest

from storage.scripts.mac_watchdog import watchdog_nextcloud_push
from storage.scripts.mac_watchdog.watchdog_contracts import WatchdogConfig
from tests.support.mac_watchdog_test_support import watchdog_config


NOW = datetime(2026, 12, 15, 6, 0, tzinfo=timezone.utc)


def _ago(**delta: float) -> str:
    return (NOW - timedelta(**delta)).isoformat()


def _share(**record: Any) -> dict[str, Any]:
    """Return one healthy share record, as the push writes it after a sync."""

    return {
        "error": "",
        "last_attempt_at": _ago(hours=2),
        "last_sync_at": _ago(hours=2),
        "counts": {"unchanged": 10, "uploaded": 1, "replaced": 0, "held": 0, "errors": 0},
        "server_only_count": 0,
        "server_only": [],
        **record,
    }


def _check(tmp_path: Path, **state: Any) -> Any:
    """Write one push state over healthy defaults and run the check at ``NOW``."""

    config = watchdog_config(tmp_path)
    payload = {
        "version": 1,
        "status": "ok",
        "reason": "",
        "last_success_at": _ago(minutes=10),
        "pushed_files": 3,
        "shares": {"IHV-UPLOAD": _share(), "IHV": _share(last_sync_at=_ago(hours=20))},
        **state,
    }
    config.nextcloud_push_state_file.write_text(json.dumps(payload), encoding="utf-8")
    return watchdog_nextcloud_push.nextcloud_push_check(config, now=NOW)


def test_missing_state_passes_before_the_agent_is_installed(tmp_path: Path) -> None:
    """Pass and say so when the push agent has not written state."""

    result = watchdog_nextcloud_push.nextcloud_push_check(watchdog_config(tmp_path), now=NOW)

    assert (result.name, result.ok) == ("nextcloud-push", True)
    assert result.details == {"state_recorded": False}


def test_recent_success_and_syncs_pass_with_their_ages(tmp_path: Path) -> None:
    """Report the last-success age and each share's sync age on a healthy state."""

    result = _check(tmp_path)

    assert result.ok
    assert result.summary == (
        "nextcloud push status=ok, last success 600s ago, "
        "last share syncs IHV 72000s, IHV-UPLOAD 7200s ago"
    )
    assert result.details["shares"]["IHV"]["last_sync_age_seconds"] == 72_000.0
    assert result.details["pushed_files"] == 3


def test_a_running_client_alerts_with_the_push_reason(tmp_path: Path) -> None:
    """Alert on the first failing run, such as one that found the desktop client running."""

    reason = "the Nextcloud client is running, so a held file would delete its local copy"
    result = _check(tmp_path, status="failing", reason=reason)

    assert not result.ok
    assert result.summary == f"nextcloud push failed: {reason}"


@pytest.mark.parametrize("status", ["", "skipped", "running"])
def test_unknown_status_alerts(tmp_path: Path, status: str) -> None:
    """Alert on a status that the push agent does not write."""

    result = _check(tmp_path, status=status)

    assert not result.ok
    assert "unsupported status" in result.summary


def test_no_successful_run_alerts(tmp_path: Path) -> None:
    """Alert when no run has succeeded yet."""

    result = _check(tmp_path, last_success_at="")

    assert not result.ok
    assert result.summary == "nextcloud push has no successful run yet"


def test_success_older_than_an_hour_alerts(tmp_path: Path) -> None:
    """Alert when the agent stopped running, even if its last run succeeded."""

    result = _check(tmp_path, last_success_at=_ago(minutes=61))

    assert not result.ok
    assert result.summary == "nextcloud push last succeeded 3660s ago (limit 3600s)"


def test_a_long_successful_run_counts_its_age_from_its_end(tmp_path: Path) -> None:
    """Count the success age from the end of the last run, so a long sync gives no alert.

    The forced sync of December 26 ran for 61 minutes. Counted from its start, the check
    failed at 3713 s until the next 10-minute run.
    """

    result = _check(
        tmp_path,
        run_started_at=_ago(minutes=71),
        last_success_at=_ago(minutes=71),
        updated_at=_ago(minutes=10),
    )

    assert result.ok, result.summary
    assert result.details["last_success_age_seconds"] == 600.0


def test_a_successful_run_that_ended_over_an_hour_ago_alerts(tmp_path: Path) -> None:
    """Alert when the end of the last successful run is older than the limit."""

    result = _check(
        tmp_path,
        run_started_at=_ago(hours=3),
        last_success_at=_ago(hours=3),
        updated_at=_ago(hours=2),
    )

    assert not result.ok
    assert result.summary == "nextcloud push last succeeded 7200s ago (limit 3600s)"


def test_a_live_run_younger_than_its_limit_stands_in_for_a_recent_success(
    tmp_path: Path,
) -> None:
    """Pass during a long daily sync, and name the run's age and phase."""

    running = {"pid": os.getpid(), "started_at": _ago(hours=5), "phase": "sync IHV"}
    result = _check(tmp_path, last_success_at=_ago(hours=5, minutes=10), running=running)

    assert result.ok
    assert result.summary.endswith(", run in progress for 18000s (sync IHV)")
    assert result.details["run_in_progress"] == {"age_seconds": 18_000.0, "phase": "sync IHV"}


def test_a_live_run_over_its_limit_alerts(tmp_path: Path) -> None:
    """Alert on a run that works longer than 12 hours, such as an upload that loops."""

    running = {"pid": os.getpid(), "started_at": _ago(hours=13), "phase": "sync IHV"}
    result = _check(tmp_path, last_success_at=_ago(hours=13, minutes=10), running=running)

    assert not result.ok
    assert result.summary == (
        "nextcloud push run in progress for 46800s (limit 43200s), in phase sync IHV; "
        "last success 47400s ago"
    )


def test_a_run_whose_process_ended_keeps_the_success_limit(tmp_path: Path) -> None:
    """Ignore the run record of a process that ended without writing its state."""

    running = {"pid": 0, "started_at": _ago(hours=2), "phase": "sync IHV"}
    result = _check(tmp_path, last_success_at=_ago(hours=2, minutes=10), running=running)

    assert not result.ok
    assert result.summary == "nextcloud push last succeeded 7800s ago (limit 3600s)"
    assert result.details["run_in_progress"] is None


def test_no_share_records_alerts(tmp_path: Path) -> None:
    """Alert when the state names no share, because then no sync has run."""

    result = _check(tmp_path, shares={})

    assert not result.ok
    assert result.summary == "nextcloud push has no share records"


def test_a_share_that_never_synced_alerts(tmp_path: Path) -> None:
    """Alert when one share has no successful sync, even when the other share is fresh."""

    shares = {"IHV-UPLOAD": _share(), "IHV": _share(last_sync_at=None)}
    result = _check(tmp_path, shares=shares)

    assert not result.ok
    assert result.summary == "nextcloud push share IHV has not synced yet"


def test_a_share_sync_older_than_36_hours_alerts(tmp_path: Path) -> None:
    """Alert when a share has gone more than 36 hours without a sync."""

    shares = {"IHV-UPLOAD": _share(last_sync_at=_ago(hours=36, seconds=1)), "IHV": _share()}
    result = _check(tmp_path, shares=shares)

    assert not result.ok
    assert (
        result.summary
        == "nextcloud push share IHV-UPLOAD last synced 129601s ago (limit 129600s)"
    )


def test_a_share_at_the_move_cap_alerts(tmp_path: Path) -> None:
    """Alert while a share waits for a forced sync after it reached the move cap."""

    shares = {"IHV-UPLOAD": _share(), "IHV": _share(blocked=True)}
    result = _check(tmp_path, shares=shares)

    assert not result.ok
    assert result.summary == "nextcloud push share IHV reached the move cap and waits for us"
    assert result.details["shares"]["IHV"]["blocked"] is True


def test_held_server_only_files_alert_until_the_next_sync(tmp_path: Path) -> None:
    """Alert with example paths while the last sync of a share held server-only files."""

    held = ["phone/IMG_1.HEIC", "phone/IMG_2.HEIC", "phone/IMG_3.HEIC", "phone/IMG_4.HEIC"]
    shares = {"IHV-UPLOAD": _share(server_only_count=5, server_only=held), "IHV": _share()}

    result = _check(tmp_path, shares=shares)
    after_next_sync = _check(tmp_path, shares={"IHV-UPLOAD": _share(), "IHV": _share()})

    assert not result.ok
    assert result.summary == (
        "nextcloud push share IHV-UPLOAD held 5 files that only the server had, such as "
        "phone/IMG_1.HEIC, phone/IMG_2.HEIC, phone/IMG_3.HEIC"
    )
    assert result.details["shares"]["IHV-UPLOAD"]["server_only"] == held
    assert after_next_sync.ok


def test_replaced_server_versions_the_mac_never_had_alert(tmp_path: Path) -> None:
    """Alert with example paths after a sync replaced versions that the Mac never had."""

    replaced = ["SORTED/a.mp4", "SORTED/b.mp4"]
    shares = {
        "IHV-UPLOAD": _share(),
        "IHV": _share(
            server_replaced_count=2,
            server_replaced=replaced,
            server_replaced_hold="IHV-PUSH-HOLD/IHV/",
        ),
    }

    result = _check(tmp_path, shares=shares)

    assert not result.ok
    assert result.summary == (
        "nextcloud push share IHV replaced 2 server versions that the Mac never had, such as "
        "SORTED/a.mp4, SORTED/b.mp4. The old versions are in IHV-PUSH-HOLD/IHV/"
    )
    assert result.details["shares"]["IHV"]["server_replaced"] == replaced


def test_invalid_timestamp_alerts(tmp_path: Path) -> None:
    """Alert when a share's sync time has no timezone."""

    shares = {"IHV-UPLOAD": _share(last_sync_at="2026-12-15T04:00:00"), "IHV": _share()}
    result = _check(tmp_path, shares=shares)

    assert not result.ok
    assert "invalid timestamp" in result.summary


def test_config_reads_the_push_limits_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Default to 1 hour, 36 hours, and 12 hours, and accept overrides from the environment."""

    monkeypatch.setenv("IHV_ARCHIVE_HEARTBEAT_TOKEN", "heartbeat-secret")
    monkeypatch.delenv("IHV_NEXTCLOUD_PUSH_MAX_AGE_SECONDS", raising=False)
    monkeypatch.delenv("IHV_NEXTCLOUD_PUSH_RUN_MAX_AGE_SECONDS", raising=False)
    monkeypatch.setenv("IHV_NEXTCLOUD_PUSH_SYNC_MAX_AGE_SECONDS", "86400")

    config = WatchdogConfig.from_environment()

    assert config.nextcloud_push_max_age_seconds == 3_600
    assert config.nextcloud_push_sync_max_age_seconds == 86_400
    assert config.nextcloud_push_run_max_age_seconds == 43_200
    assert config.nextcloud_push_state_file.name == "nextcloud-push-state.json"
