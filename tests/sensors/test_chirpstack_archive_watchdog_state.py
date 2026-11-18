"""Contracts for persisted upload, backup, and checksum-audit watchdog checks."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

import pytest

from sensors.chirpstack.local_archive import watchdog_state_checks
from tests.support.chirpstack_watchdog_test_support import watchdog_config


def test_nightly_upload_check_alerts_on_failure_and_reconcile_deadline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Bound stalled reconciliation while permitting active and completed uploads."""

    config = watchdog_config(tmp_path)
    monkeypatch.setattr(watchdog_state_checks, "pid_is_alive", lambda _pid: True)
    now = datetime(2026, 8, 24, 10, 0, tzinfo=timezone.utc)

    assert watchdog_state_checks.nightly_upload_check(config, now=now).ok
    running = {
        "status": "running",
        "stage": "pre-upload-reconcile",
        "stage_started_at": "2026-08-24T09:50:00Z",
        "reason": "reconciling external storage",
        "pid": 1234,
    }
    config.nightly_upload_state_file.write_text(json.dumps(running), encoding="utf-8")
    assert watchdog_state_checks.nightly_upload_check(config, now=now).ok

    running["stage_started_at"] = "2026-08-24T09:44:59Z"
    config.nightly_upload_state_file.write_text(json.dumps(running), encoding="utf-8")
    overdue = watchdog_state_checks.nightly_upload_check(config, now=now)
    assert not overdue.ok
    assert overdue.name == "nightly-upload"
    assert "limit 900s" in overdue.summary

    running.update(status="failing", reason="external volume did not respond")
    config.nightly_upload_state_file.write_text(json.dumps(running), encoding="utf-8")
    failed = watchdog_state_checks.nightly_upload_check(config, now=now)
    assert not failed.ok
    assert "external volume did not respond" in failed.summary

    running.update(status="ok", stage="complete", stage_started_at="2026-08-20T00:00:00Z")
    config.nightly_upload_state_file.write_text(json.dumps(running), encoding="utf-8")
    assert watchdog_state_checks.nightly_upload_check(config, now=now).ok


def test_archive_backup_reports_missing_failed_and_stale_receipts(tmp_path: Path) -> None:
    """Alert on a missed or failed daily backup, using its verified completion time."""

    config = watchdog_config(tmp_path)
    now = datetime(2026, 9, 28, 19, 0, tzinfo=timezone.utc)
    missing = watchdog_state_checks.archive_backup_check(config, now=now)
    assert missing.name == "archive-backup" and not missing.ok

    receipt = {
        "status": "ok",
        "backup_file": "chirpstack_integration-20260928T184632Z.dump.age",
        "bytes": 282_050_126,
        "sha256": "a" * 64,
        "completed_at": "2026-09-28T18:51:25+00:00",
    }
    config.archive_backup_state_file.write_text(json.dumps(receipt), encoding="utf-8")
    assert watchdog_state_checks.archive_backup_check(config, now=now).ok
    stale = watchdog_state_checks.archive_backup_check(config, now=now + timedelta(hours=36))
    assert not stale.ok and "limit 129600s" in stale.summary

    receipt.update(status="failing", failed_at="2026-09-29T01:00:00Z", exit_code=1)
    config.archive_backup_state_file.write_text(json.dumps(receipt), encoding="utf-8")
    failed = watchdog_state_checks.archive_backup_check(config, now=now)
    assert not failed.ok and "exit code 1" in failed.summary

    receipt.update(status="ok", completed_at="not a timestamp")
    config.archive_backup_state_file.write_text(json.dumps(receipt), encoding="utf-8")
    assert not watchdog_state_checks.archive_backup_check(config, now=now).ok
    receipt.update(completed_at="2026-09-28T18:51:25+00:00", sha256="bad")
    config.archive_backup_state_file.write_text(json.dumps(receipt), encoding="utf-8")
    assert not watchdog_state_checks.archive_backup_check(config, now=now).ok
    receipt.update(sha256="a" * 64, completed_at="2026-09-28T19:00:01+00:00")
    config.archive_backup_state_file.write_text(json.dumps(receipt), encoding="utf-8")
    future = watchdog_state_checks.archive_backup_check(config, now=now)
    assert not future.ok and "in the future" in future.summary


def test_companion_backups_require_complete_fresh_receipts(tmp_path: Path) -> None:
    """Fail each backup check when its Mac receipt is missing, stale, or incomplete."""

    config = watchdog_config(tmp_path)
    now = datetime(2026, 9, 29, 12, 0, tzinfo=timezone.utc)
    core_path = tmp_path / "chirpstack-core-backup-state.json"
    state_path = tmp_path / "chirpstack-service-state-backup-state.json"
    assert not watchdog_state_checks.companion_backup_check(config, "core-backup", now=now).ok
    assert not watchdog_state_checks.companion_backup_check(
        config, "service-state-backup", now=now
    ).ok

    core = {
        "status": "ok",
        "completed_at": "2026-09-29T11:10:00Z",
        "backup_file": "chirpstack-20260929T110948Z.dump.age",
        "bytes": 4_239_707,
        "sha256": "a" * 64,
    }
    state = {
        "status": "ok",
        "completed_at": "2026-09-29T11:45:00Z",
        "backups": {
            component: {"backup_file": filename, "bytes": 100, "sha256": "b" * 64}
            for component, filename in (
                ("redis", "redis-20260929T113720Z.rdb.age"),
                ("mosquitto", "mosquitto-20260929T114230Z.db.age"),
                ("mosquitto_archive", "mosquitto_archive-20260929T114230Z.db.age"),
            )
        },
    }
    core_path.write_text(json.dumps(core), encoding="utf-8")
    state_path.write_text(json.dumps(state), encoding="utf-8")
    assert watchdog_state_checks.companion_backup_check(config, "core-backup", now=now).ok
    assert watchdog_state_checks.companion_backup_check(
        config, "service-state-backup", now=now
    ).ok

    del state["backups"]["mosquitto_archive"]
    state_path.write_text(json.dumps(state), encoding="utf-8")
    assert not watchdog_state_checks.companion_backup_check(
        config, "service-state-backup", now=now
    ).ok
    assert not watchdog_state_checks.companion_backup_check(
        config, "core-backup", now=now + timedelta(days=2)
    ).ok


def test_checksum_audit_has_separate_alert_identity_and_weekly_freshness(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Audit state cannot replace the nightly-upload alert or hide a missed run."""

    config = watchdog_config(tmp_path)
    now = datetime(2026, 9, 25, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(watchdog_state_checks, "pid_is_alive", lambda _pid: True)
    missing = watchdog_state_checks.checksum_audit_check(config, now=now)
    assert missing.name == "checksum-audit" and not missing.ok
    assert watchdog_state_checks.nightly_upload_check(config, now=now).name == "nightly-upload"

    state = {
        "status": "ok",
        "stage": "checksum-audit",
        "run_started_at": "2026-09-20T04:00:00Z",
        "reason": "Read-only checksum audit completed.",
        "pid": 1234,
    }
    config.checksum_audit_state_file.write_text(json.dumps(state), encoding="utf-8")
    assert watchdog_state_checks.checksum_audit_check(config, now=now).ok
    state["run_started_at"] = "2026-09-14T11:59:59Z"
    config.checksum_audit_state_file.write_text(json.dumps(state), encoding="utf-8")
    stale = watchdog_state_checks.checksum_audit_check(config, now=now)
    assert not stale.ok and "limit 864000s" in stale.summary

    state.update(status="failing", run_started_at="2026-09-25T11:00:00Z")
    config.checksum_audit_state_file.write_text(json.dumps(state), encoding="utf-8")
    failed = watchdog_state_checks.checksum_audit_check(config, now=now)
    assert not failed.ok and "checksum audit failed" in failed.summary
    assert watchdog_state_checks.nightly_upload_check(config, now=now).ok


def test_checksum_audit_running_process_and_state_contract(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catch a stopped or over-deadline audit without inspecting media contents."""

    config = watchdog_config(tmp_path)
    now = datetime(2026, 9, 25, 12, 0, tzinfo=timezone.utc)
    state = {
        "status": "running",
        "run_started_at": "2026-09-25T11:00:00Z",
        "pid": 1234,
    }
    config.checksum_audit_state_file.write_text(json.dumps(state), encoding="utf-8")
    monkeypatch.setattr(watchdog_state_checks, "pid_is_alive", lambda _pid: False)
    assert not watchdog_state_checks.checksum_audit_check(config, now=now).ok
    monkeypatch.setattr(watchdog_state_checks, "pid_is_alive", lambda _pid: True)
    assert watchdog_state_checks.checksum_audit_check(config, now=now).ok
    state["run_started_at"] = "2026-09-22T11:59:59Z"
    config.checksum_audit_state_file.write_text(json.dumps(state), encoding="utf-8")
    assert not watchdog_state_checks.checksum_audit_check(config, now=now).ok
    config.checksum_audit_state_file.write_text("{invalid", encoding="utf-8")
    assert not watchdog_state_checks.checksum_audit_check(config, now=now).ok


def test_nightly_upload_check_alerts_when_running_pid_is_gone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Expose a forcibly interrupted wrapper instead of trusting stale running state."""

    config = watchdog_config(tmp_path)
    config.nightly_upload_state_file.write_text(
        json.dumps(
            {
                "status": "running",
                "stage": "upload",
                "stage_started_at": "2026-08-28T12:00:00Z",
                "pid": 1234,
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(watchdog_state_checks, "pid_is_alive", lambda _pid: False)

    result = watchdog_state_checks.nightly_upload_check(
        config,
        now=datetime(2026, 8, 28, 12, 1, tzinfo=timezone.utc),
    )

    assert not result.ok
    assert result.details["process_alive"] is False
    assert "pid 1234 is not active" in result.summary


@pytest.mark.parametrize("text", [None, "{invalid", "[]", "null", "42", '"text"', ""])
def test_state_read_keeps_missing_or_invalid_state_empty(
    tmp_path: Path, text: str | None
) -> None:
    """Let each caller apply its own missing-state policy after a failed read."""

    path = tmp_path / "state.json"
    if text is not None:
        path.write_text(text, encoding="utf-8")
    assert watchdog_state_checks.load_state(path) == {}
    path.write_text('{"status": "running", "pid": 1234}', encoding="utf-8")
    assert watchdog_state_checks.load_state(path) == {"status": "running", "pid": 1234}


def test_state_read_handles_unreadable_paths(tmp_path: Path) -> None:
    """Treat a directory in place of a state file as missing state."""

    assert watchdog_state_checks.load_state(tmp_path) == {}


@pytest.mark.parametrize("value", [None, "bad", 0, -1])
def test_invalid_pid_does_not_probe_process(
    value: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reject invalid identifiers before any OS process probe."""

    def reject_probe(*_args: object) -> None:
        pytest.fail("Invalid process identifiers must not reach os.kill")

    monkeypatch.setattr(watchdog_state_checks.os, "kill", reject_probe)
    assert not watchdog_state_checks.pid_is_alive(value)


@pytest.mark.parametrize("error", [None, ProcessLookupError, PermissionError])
def test_pid_probe_retains_signal_zero_and_error_policy(
    monkeypatch: pytest.MonkeyPatch, error: type[OSError] | None
) -> None:
    """Accept only successful signal-zero probes, including string state identifiers."""

    calls: list[tuple[int, int]] = []

    def probe(pid: int, signal: int) -> None:
        calls.append((pid, signal))
        if error is not None:
            raise error("process probe rejected")

    monkeypatch.setattr(watchdog_state_checks.os, "kill", probe)
    assert watchdog_state_checks.pid_is_alive("1234") is (error is None)
    assert calls == [(1234, 0)]
