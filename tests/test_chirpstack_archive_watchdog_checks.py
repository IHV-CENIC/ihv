"""Contracts for the archive watchdog host, restart, disk, and upload checks."""

from __future__ import annotations

from collections import namedtuple
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

import pytest

from sensors.chirpstack.local_archive import watchdog_checks
from tests.chirpstack_watchdog_test_support import StaticRunner, watchdog_config


def test_restart_check_records_baseline_then_detects_only_increases() -> None:
    """Record the first restart counts, then alert only on an increase or a new container."""

    services = {
        "mosquitto": {"Id": "primary-a", "RestartCount": 2},
        "mosquitto-archive": {"Id": "private-a", "RestartCount": 0},
    }

    baseline, counts, container_ids = watchdog_checks._restart_check(services, {})
    previous = {"restart_counts": counts, "container_ids": container_ids}
    steady, _, _ = watchdog_checks._restart_check(services, previous)
    restarted, _, _ = watchdog_checks._restart_check(
        {**services, "mosquitto": {"Id": "primary-a", "RestartCount": 3}},
        previous,
    )
    replaced, _, _ = watchdog_checks._restart_check(
        {**services, "mosquitto": {"Id": "primary-b", "RestartCount": 0}},
        previous,
    )

    assert baseline.ok and baseline.details["baseline"]
    assert steady.ok
    assert not restarted.ok
    assert restarted.details["increases"]["mosquitto"] == {
        "previous": 2,
        "current": 3,
    }
    assert not replaced.ok
    assert replaced.details["replacements"]["mosquitto"] == {
        "previous": "primary-a",
        "current": "primary-b",
    }

    replaced_and_restarted, _, _ = watchdog_checks._restart_check(
        {**services, "mosquitto": {"Id": "primary-b", "RestartCount": 3}},
        previous,
    )
    assert not replaced_and_restarted.ok
    assert replaced_and_restarted.details["increases"] == restarted.details["increases"]
    assert replaced_and_restarted.details["replacements"] == replaced.details["replacements"]


def test_disk_check_covers_host_broker_and_postgres_storage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Report disk use for the host, both brokers, and Postgres storage."""

    config = watchdog_config(tmp_path)
    DiskUsage = namedtuple("DiskUsage", "total used free")
    monkeypatch.setattr(
        watchdog_checks.shutil,
        "disk_usage",
        lambda _path: DiskUsage(100, 40, 60),
    )
    runner = StaticRunner(
        "Filesystem 1024-blocks Used Available Capacity Mounted on\nvol 100 40 60 40% /data"
    )

    check = watchdog_checks._disk_check(config, runner)

    assert check.ok
    assert check.details["percentages"] == {
        "host": 40,
        "mosquitto": 40,
        "mosquitto-archive": 40,
        "postgres": 40,
    }


def test_nightly_upload_check_alerts_on_failure_and_reconcile_deadline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Bound stalled reconciliation while permitting active and completed uploads."""

    config = watchdog_config(tmp_path)
    monkeypatch.setattr(watchdog_checks, "_pid_is_alive", lambda _pid: True)
    now = datetime(2026, 8, 24, 10, 0, tzinfo=timezone.utc)

    assert watchdog_checks._nightly_upload_check(config, now=now).ok
    running = {
        "status": "running",
        "stage": "pre-upload-reconcile",
        "stage_started_at": "2026-08-24T09:50:00Z",
        "reason": "reconciling external storage",
        "pid": 1234,
    }
    config.nightly_upload_state_file.write_text(json.dumps(running), encoding="utf-8")
    assert watchdog_checks._nightly_upload_check(config, now=now).ok

    running["stage_started_at"] = "2026-08-24T09:44:59Z"
    config.nightly_upload_state_file.write_text(json.dumps(running), encoding="utf-8")
    overdue = watchdog_checks._nightly_upload_check(config, now=now)
    assert not overdue.ok
    assert overdue.name == "nightly-upload"
    assert "limit 900s" in overdue.summary

    running.update(status="failing", reason="external volume did not respond")
    config.nightly_upload_state_file.write_text(json.dumps(running), encoding="utf-8")
    failed = watchdog_checks._nightly_upload_check(config, now=now)
    assert not failed.ok
    assert "external volume did not respond" in failed.summary

    running.update(status="ok", stage="complete", stage_started_at="2026-08-20T00:00:00Z")
    config.nightly_upload_state_file.write_text(json.dumps(running), encoding="utf-8")
    assert watchdog_checks._nightly_upload_check(config, now=now).ok


def test_archive_backup_reports_missing_failed_and_stale_receipts(tmp_path: Path) -> None:
    """Alert on a missed or failed daily backup, using its verified completion time."""

    config = watchdog_config(tmp_path)
    now = datetime(2026, 9, 28, 19, 0, tzinfo=timezone.utc)
    missing = watchdog_checks._archive_backup_check(config, now=now)
    assert missing.name == "archive-backup" and not missing.ok

    receipt = {
        "status": "ok",
        "backup_file": "chirpstack_integration-20260928T184632Z.dump.age",
        "bytes": 282_050_126,
        "sha256": "a" * 64,
        "completed_at": "2026-09-28T18:51:25+00:00",
    }
    config.archive_backup_state_file.write_text(json.dumps(receipt), encoding="utf-8")
    assert watchdog_checks._archive_backup_check(config, now=now).ok
    stale = watchdog_checks._archive_backup_check(config, now=now + timedelta(hours=36))
    assert not stale.ok and "limit 129600s" in stale.summary

    receipt.update(status="failing", failed_at="2026-09-29T01:00:00Z", exit_code=1)
    config.archive_backup_state_file.write_text(json.dumps(receipt), encoding="utf-8")
    failed = watchdog_checks._archive_backup_check(config, now=now)
    assert not failed.ok and "exit code 1" in failed.summary

    receipt.update(status="ok", completed_at="not a timestamp")
    config.archive_backup_state_file.write_text(json.dumps(receipt), encoding="utf-8")
    assert not watchdog_checks._archive_backup_check(config, now=now).ok
    receipt.update(completed_at="2026-09-28T18:51:25+00:00", sha256="bad")
    config.archive_backup_state_file.write_text(json.dumps(receipt), encoding="utf-8")
    assert not watchdog_checks._archive_backup_check(config, now=now).ok
    receipt.update(sha256="a" * 64, completed_at="2026-09-28T19:00:01+00:00")
    config.archive_backup_state_file.write_text(json.dumps(receipt), encoding="utf-8")
    future = watchdog_checks._archive_backup_check(config, now=now)
    assert not future.ok and "in the future" in future.summary


def test_companion_backups_require_complete_fresh_receipts(tmp_path: Path) -> None:
    """Fail each backup check when its Mac receipt is missing, stale, or incomplete."""

    config = watchdog_config(tmp_path)
    now = datetime(2026, 9, 29, 12, 0, tzinfo=timezone.utc)
    core_path = tmp_path / "chirpstack-core-backup-state.json"
    state_path = tmp_path / "chirpstack-service-state-backup-state.json"
    assert not watchdog_checks._companion_backup_check(config, "core-backup", now=now).ok
    assert not watchdog_checks._companion_backup_check(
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
    assert watchdog_checks._companion_backup_check(config, "core-backup", now=now).ok
    assert watchdog_checks._companion_backup_check(config, "service-state-backup", now=now).ok

    del state["backups"]["mosquitto_archive"]
    state_path.write_text(json.dumps(state), encoding="utf-8")
    assert not watchdog_checks._companion_backup_check(
        config, "service-state-backup", now=now
    ).ok
    assert not watchdog_checks._companion_backup_check(
        config, "core-backup", now=now + timedelta(days=2)
    ).ok


def test_checksum_audit_has_separate_alert_identity_and_weekly_freshness(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Audit state cannot replace the nightly-upload alert or hide a missed run."""

    config = watchdog_config(tmp_path)
    now = datetime(2026, 9, 25, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(watchdog_checks, "_pid_is_alive", lambda _pid: True)
    missing = watchdog_checks._checksum_audit_check(config, now=now)
    assert missing.name == "checksum-audit" and not missing.ok
    assert watchdog_checks._nightly_upload_check(config, now=now).name == "nightly-upload"

    state = {
        "status": "ok",
        "stage": "checksum-audit",
        "run_started_at": "2026-09-20T04:00:00Z",
        "reason": "Read-only checksum audit completed.",
        "pid": 1234,
    }
    config.checksum_audit_state_file.write_text(json.dumps(state), encoding="utf-8")
    assert watchdog_checks._checksum_audit_check(config, now=now).ok
    state["run_started_at"] = "2026-09-14T11:59:59Z"
    config.checksum_audit_state_file.write_text(json.dumps(state), encoding="utf-8")
    stale = watchdog_checks._checksum_audit_check(config, now=now)
    assert not stale.ok and "limit 864000s" in stale.summary

    state.update(status="failing", run_started_at="2026-09-25T11:00:00Z")
    config.checksum_audit_state_file.write_text(json.dumps(state), encoding="utf-8")
    failed = watchdog_checks._checksum_audit_check(config, now=now)
    assert not failed.ok and "checksum audit failed" in failed.summary
    assert watchdog_checks._nightly_upload_check(config, now=now).ok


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
    monkeypatch.setattr(watchdog_checks, "_pid_is_alive", lambda _pid: False)
    assert not watchdog_checks._checksum_audit_check(config, now=now).ok
    monkeypatch.setattr(watchdog_checks, "_pid_is_alive", lambda _pid: True)
    assert watchdog_checks._checksum_audit_check(config, now=now).ok
    state["run_started_at"] = "2026-09-22T11:59:59Z"
    config.checksum_audit_state_file.write_text(json.dumps(state), encoding="utf-8")
    assert not watchdog_checks._checksum_audit_check(config, now=now).ok
    config.checksum_audit_state_file.write_text("{invalid", encoding="utf-8")
    assert not watchdog_checks._checksum_audit_check(config, now=now).ok


def test_nextcloud_temp_audit_is_cached_and_alerts_on_aged_chunks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keep the expensive tree scan periodic while retaining its alert state each minute."""

    config = watchdog_config(tmp_path)
    monkeypatch.setattr(watchdog_checks, "_upload_bisync_is_running", lambda: False)
    config.nextcloud_unsorted_root.mkdir()
    now = datetime(2026, 8, 28, 12, 0, tzinfo=timezone.utc)
    chunk = config.nextcloud_unsorted_root / "video.MP4-chunking-123-2-0"
    chunk.write_bytes(b"chunk")
    old_epoch = datetime(2026, 8, 26, 12, 0, tzinfo=timezone.utc).timestamp()
    __import__("os").utime(chunk, (old_epoch, old_epoch))

    initial = watchdog_checks._nextcloud_temp_file_check(config, now=now)
    cached = watchdog_checks._nextcloud_temp_file_check(
        config,
        now=now.replace(minute=1),
    )
    confirmed = watchdog_checks._nextcloud_temp_file_check(
        config,
        now=now + timedelta(hours=6, seconds=1),
    )

    assert initial.ok
    assert initial.name == "nextcloud-temp-files"
    assert "1 aged candidate" in initial.summary
    assert initial.details["cached"] is False
    assert cached.details["cached"] is True
    assert cached.summary == initial.summary
    assert not confirmed.ok
    assert "1 orphaned Nextcloud chunk" in confirmed.summary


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
    monkeypatch.setattr(watchdog_checks, "_pid_is_alive", lambda _pid: False)

    result = watchdog_checks._nightly_upload_check(
        config,
        now=datetime(2026, 8, 28, 12, 1, tzinfo=timezone.utc),
    )

    assert not result.ok
    assert result.details["process_alive"] is False
    assert "pid 1234 is not active" in result.summary


def test_nextcloud_temp_audit_defers_while_nightly_upload_uses_tree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Avoid a full external-tree walk while rclone is reading the same source."""

    config = watchdog_config(tmp_path)
    monkeypatch.setattr(watchdog_checks, "_pid_is_alive", lambda _pid: True)
    monkeypatch.setattr(watchdog_checks, "_upload_bisync_is_running", lambda: False)
    config.nextcloud_unsorted_root.mkdir()
    config.nightly_upload_state_file.write_text(
        json.dumps({"status": "running", "stage": "upload", "pid": 1234}),
        encoding="utf-8",
    )

    result = watchdog_checks._nextcloud_temp_file_check(config)

    assert result.ok
    assert result.details == {
        "deferred": True,
        "reason": "nightly-upload-active",
        "upload_stage": "upload",
    }
    assert not config.nextcloud_temp_audit_state_file.exists()


def test_stale_upload_state_does_not_block_nextcloud_audit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Do not defer forever after a forcibly stopped uploader leaves stale state."""

    config = watchdog_config(tmp_path)
    config.nextcloud_unsorted_root.mkdir()
    config.nightly_upload_state_file.write_text(
        json.dumps({"status": "running", "stage": "upload", "pid": 1234}),
        encoding="utf-8",
    )
    monkeypatch.setattr(watchdog_checks, "_pid_is_alive", lambda _pid: False)
    monkeypatch.setattr(watchdog_checks, "_upload_bisync_is_running", lambda: False)

    result = watchdog_checks._nextcloud_temp_file_check(config)

    assert result.ok
    assert not result.details.get("deferred", False)
    assert config.nextcloud_temp_audit_state_file.exists()


def test_nextcloud_temp_audit_defers_while_local_bisync_uses_tree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Avoid the full tree walk while external-to-NVMe bisync is active."""

    config = watchdog_config(tmp_path)
    monkeypatch.setattr(watchdog_checks, "_upload_bisync_is_running", lambda: True)

    result = watchdog_checks._nextcloud_temp_file_check(config)

    assert result.ok
    assert result.details == {"deferred": True, "reason": "upload-bisync-active"}
    assert not config.nextcloud_temp_audit_state_file.exists()
