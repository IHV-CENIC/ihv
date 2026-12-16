"""Contracts for the archive watchdog host, restart, disk, and Nextcloud checks."""

from __future__ import annotations

from collections import namedtuple
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import subprocess

import pytest

from storage.scripts.mac_watchdog import (
    watchdog_checks,
    watchdog_contracts,
    watchdog_nextcloud_audit,
    watchdog_state_checks,
)
from tests.support.mac_watchdog_test_support import StaticRunner, watchdog_config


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


@pytest.mark.parametrize("data_directory", ["data", "18/docker"])
def test_postgres_disk_check_uses_the_active_container_data_directory(
    tmp_path: Path, data_directory: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Measure the real PGDATA filesystem across PostgreSQL image layouts."""
    active = tmp_path / data_directory
    active.mkdir(parents=True)
    DiskUsage = namedtuple("DiskUsage", "total used free")
    monkeypatch.setattr(
        watchdog_checks.shutil, "disk_usage", lambda _path: DiskUsage(100, 40, 60)
    )
    output = (
        "Filesystem 1024-blocks Used Available Capacity Mounted on\nvol 100 40 60 40% /data"
    )

    class ContainerRunner(StaticRunner):
        def run(self, command):
            if "postgres" in command:
                index = command.index("postgres")
                result = subprocess.run(
                    command[index + 1 :],
                    env={"PGDATA": str(active)},
                    capture_output=True,
                    text=True,
                    check=True,
                )
                return result.stdout
            return super().run(command)

    check = watchdog_checks._disk_check(watchdog_config(tmp_path), ContainerRunner(output))
    percent = check.details["percentages"]["postgres"]
    assert 0 <= percent <= 100
    assert check.ok == (percent < 85)


def test_nextcloud_temp_audit_is_cached_and_alerts_on_aged_chunks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keep the expensive tree scan periodic while retaining its alert state each minute."""

    config = watchdog_config(tmp_path)
    monkeypatch.setattr(watchdog_nextcloud_audit, "_upload_bisync_is_running", lambda: False)
    config.nextcloud_roots[0].mkdir()
    now = datetime(2026, 8, 28, 12, 0, tzinfo=timezone.utc)
    chunk = config.nextcloud_roots[0] / "video.MP4-chunking-123-2-0"
    chunk.write_bytes(b"chunk")
    old_epoch = datetime(2026, 8, 26, 12, 0, tzinfo=timezone.utc).timestamp()
    __import__("os").utime(chunk, (old_epoch, old_epoch))

    initial = watchdog_nextcloud_audit._nextcloud_temp_file_check(config, now=now)
    cached = watchdog_nextcloud_audit._nextcloud_temp_file_check(
        config,
        now=now.replace(minute=1),
    )
    confirmed = watchdog_nextcloud_audit._nextcloud_temp_file_check(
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


def _aged_chunk(config: watchdog_contracts.WatchdogConfig) -> None:
    """Leave one Nextcloud chunk that was last changed two days before the audits."""

    config.nextcloud_roots[0].mkdir()
    chunk = config.nextcloud_roots[0] / "video.MP4-chunking-123-2-0"
    chunk.write_bytes(b"chunk")
    old_epoch = datetime(2026, 8, 26, 12, 0, tzinfo=timezone.utc).timestamp()
    __import__("os").utime(chunk, (old_epoch, old_epoch))


def test_watchdog_reads_the_audit_agent_verdict_without_scanning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Report the agent's last verdict each minute, so a tree scan never delays the heartbeat.

    On December 16 the scan ran inside the watchdog and held back its heartbeat for 173 to
    460 seconds every 6 hours.
    """

    config = watchdog_config(tmp_path)
    monkeypatch.setattr(watchdog_nextcloud_audit, "_upload_bisync_is_running", lambda: False)
    _aged_chunk(config)
    now = datetime(2026, 8, 28, 12, 0, tzinfo=timezone.utc)
    candidate = watchdog_nextcloud_audit.run_audit(config, now=now)
    later = now + timedelta(hours=6, seconds=1)
    confirmed = watchdog_nextcloud_audit.run_audit(config, now=later)

    def no_scan(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("the watchdog must not scan the Nextcloud trees")

    monkeypatch.setattr(watchdog_nextcloud_audit, "_audit_nextcloud_temp_files", no_scan)
    read = watchdog_nextcloud_audit.result_check(config, now=later + timedelta(minutes=4))

    assert candidate.ok and "1 aged candidate" in candidate.summary
    assert not confirmed.ok
    assert read.name == "nextcloud-temp-files"
    assert not read.ok
    assert read.summary == confirmed.summary
    assert read.details["orphan_file_count"] == 1
    assert read.details["result_age_seconds"] == 240
    assert config.nextcloud_temp_audit_result_file.stat().st_mode & 0o777 == 0o600
    assert config.nextcloud_temp_audit_result_file.parent.stat().st_mode & 0o777 == 0o700


def test_watchdog_fails_a_missing_unreadable_or_stale_audit_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Fail when the agent left no verdict, an unreadable one, or one older than its limit."""

    config = watchdog_config(tmp_path)
    monkeypatch.setattr(watchdog_nextcloud_audit, "_upload_bisync_is_running", lambda: False)
    config.nextcloud_roots[0].mkdir()
    now = datetime(2026, 8, 28, 12, 0, tzinfo=timezone.utc)

    missing = watchdog_nextcloud_audit.result_check(config, now=now)
    config.nextcloud_temp_audit_result_file.write_text("{invalid", encoding="utf-8")
    unreadable = watchdog_nextcloud_audit.result_check(config, now=now)
    watchdog_nextcloud_audit.run_audit(config, now=now)
    fresh = watchdog_nextcloud_audit.result_check(config, now=now + timedelta(seconds=3_600))
    stale = watchdog_nextcloud_audit.result_check(config, now=now + timedelta(seconds=3_601))

    for result in (missing, unreadable):
        assert not result.ok
        assert result.summary == "no readable result from the nextcloud-temp-audit agent"
    assert fresh.ok
    assert not stale.ok
    assert stale.summary.startswith(
        "the nextcloud-temp-audit result is 3601s old (limit 3600s)"
    )
    assert stale.details["last_ok"] is True


def test_audit_agent_logs_one_verdict_line_per_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Print one JSON line per agent run, so the agent's own log traces each scan."""

    monkeypatch.setenv("IHV_ARCHIVE_HEARTBEAT_TOKEN", "heartbeat-secret")
    monkeypatch.setenv("IHV_ARCHIVE_WATCHDOG_STATE_DIRECTORY", str(tmp_path / "state"))
    monkeypatch.setenv("IHV_NEXTCLOUD_ROOTS", str(tmp_path / "tree"))
    (tmp_path / "tree").mkdir()
    monkeypatch.setattr(watchdog_nextcloud_audit, "_upload_bisync_is_running", lambda: False)

    assert watchdog_nextcloud_audit.main() == 0

    (line,) = capsys.readouterr().out.splitlines()
    record = json.loads(line)
    assert record["check"]["name"] == "nextcloud-temp-files"
    assert record["check"]["ok"] is True
    assert (tmp_path / "state/nextcloud-temp-audit-result.json").exists()


@pytest.mark.parametrize("deferral", ["nightly-upload-active", "upload-bisync-active"])
def test_deferred_nextcloud_audit_keeps_the_last_orphan_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, deferral: str
) -> None:
    """Report the last audit while the tree is busy, so a deferral is not a recovery."""

    config = watchdog_config(tmp_path)
    monkeypatch.setattr(watchdog_nextcloud_audit, "_upload_bisync_is_running", lambda: False)
    config.nextcloud_roots[0].mkdir()
    now = datetime(2026, 8, 28, 12, 0, tzinfo=timezone.utc)
    chunk = config.nextcloud_roots[0] / "video.MP4-chunking-123-2-0"
    chunk.write_bytes(b"chunk")
    old_epoch = datetime(2026, 8, 26, 12, 0, tzinfo=timezone.utc).timestamp()
    __import__("os").utime(chunk, (old_epoch, old_epoch))
    watchdog_nextcloud_audit._nextcloud_temp_file_check(config, now=now)
    confirmed = watchdog_nextcloud_audit._nextcloud_temp_file_check(
        config, now=now + timedelta(hours=6, seconds=1)
    )
    saved_state = config.nextcloud_temp_audit_state_file.read_text(encoding="utf-8")
    if deferral == "nightly-upload-active":
        monkeypatch.setattr(watchdog_state_checks, "pid_is_alive", lambda _pid: True)
        config.nightly_upload_state_file.write_text(
            json.dumps({"status": "running", "stage": "upload", "pid": 1234}),
            encoding="utf-8",
        )
    else:
        monkeypatch.setattr(
            watchdog_nextcloud_audit, "_upload_bisync_is_running", lambda: True
        )

    deferred = watchdog_nextcloud_audit._nextcloud_temp_file_check(
        config, now=now + timedelta(hours=13)
    )

    assert not confirmed.ok
    assert not deferred.ok
    assert deferred.summary.startswith(confirmed.summary)
    assert deferred.details["deferred"] is True
    assert deferred.details["reason"] == deferral
    assert deferred.details["cached"] is True
    assert deferred.details["orphan_file_count"] == 1
    assert config.nextcloud_temp_audit_state_file.read_text(encoding="utf-8") == saved_state


def test_deferred_nextcloud_audit_keeps_the_last_clean_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Stay healthy through a deferral when the last audit found no orphaned chunks."""

    config = watchdog_config(tmp_path)
    monkeypatch.setattr(watchdog_nextcloud_audit, "_upload_bisync_is_running", lambda: False)
    config.nextcloud_roots[0].mkdir()
    now = datetime(2026, 8, 28, 12, 0, tzinfo=timezone.utc)
    clean = watchdog_nextcloud_audit._nextcloud_temp_file_check(config, now=now)
    monkeypatch.setattr(watchdog_nextcloud_audit, "_upload_bisync_is_running", lambda: True)

    deferred = watchdog_nextcloud_audit._nextcloud_temp_file_check(
        config, now=now + timedelta(hours=7)
    )

    assert clean.ok and deferred.ok
    assert deferred.summary.startswith(clean.summary)
    assert deferred.details["deferred"] is True
    assert deferred.details["reason"] == "upload-bisync-active"
    assert deferred.details["orphan_file_count"] == 0


def test_unreadable_nextcloud_folder_fails_the_audit_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Fail when a folder cannot be listed, rather than report it as empty."""

    config = watchdog_config(tmp_path)
    monkeypatch.setattr(watchdog_nextcloud_audit, "_upload_bisync_is_running", lambda: False)
    blocked = config.nextcloud_roots[0] / "M3M"
    blocked.mkdir(parents=True)
    blocked.chmod(0)
    try:
        result = watchdog_nextcloud_audit._nextcloud_temp_file_check(config)
    finally:
        blocked.chmod(0o755)

    assert not result.ok
    assert result.summary.startswith("Nextcloud temporary-file audit failed:")
    assert result.details["error_type"] == "PermissionError"


def test_nextcloud_temp_audit_defers_while_nightly_upload_uses_tree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Avoid a full external-tree walk while rclone is reading the same source."""

    config = watchdog_config(tmp_path)
    monkeypatch.setattr(watchdog_state_checks, "pid_is_alive", lambda _pid: True)
    monkeypatch.setattr(watchdog_nextcloud_audit, "_upload_bisync_is_running", lambda: False)
    config.nextcloud_roots[0].mkdir()
    config.nightly_upload_state_file.write_text(
        json.dumps({"status": "running", "stage": "upload", "pid": 1234}),
        encoding="utf-8",
    )

    result = watchdog_nextcloud_audit._nextcloud_temp_file_check(config)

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
    config.nextcloud_roots[0].mkdir()
    config.nightly_upload_state_file.write_text(
        json.dumps({"status": "running", "stage": "upload", "pid": 1234}),
        encoding="utf-8",
    )
    monkeypatch.setattr(watchdog_state_checks, "pid_is_alive", lambda _pid: False)
    monkeypatch.setattr(watchdog_nextcloud_audit, "_upload_bisync_is_running", lambda: False)

    result = watchdog_nextcloud_audit._nextcloud_temp_file_check(config)

    assert result.ok
    assert not result.details.get("deferred", False)
    assert config.nextcloud_temp_audit_state_file.exists()


def test_nextcloud_temp_audit_defers_while_local_bisync_uses_tree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Avoid the full tree walk while external-to-NVMe bisync is active."""

    config = watchdog_config(tmp_path)
    monkeypatch.setattr(watchdog_nextcloud_audit, "_upload_bisync_is_running", lambda: True)

    result = watchdog_nextcloud_audit._nextcloud_temp_file_check(config)

    assert result.ok
    assert result.details == {"deferred": True, "reason": "upload-bisync-active"}
    assert not config.nextcloud_temp_audit_state_file.exists()


def test_config_scans_the_three_synced_trees_by_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Default to both IHV-UPLOAD trees and IHV, and accept a colon-separated override."""

    monkeypatch.setenv("IHV_ARCHIVE_HEARTBEAT_TOKEN", "heartbeat-secret")
    monkeypatch.delenv("IHV_NEXTCLOUD_ROOTS", raising=False)
    assert watchdog_contracts.WatchdogConfig.from_environment().nextcloud_roots == (
        Path("/Volumes/ihv-cenic-nvme/IHV-UPLOAD"),
        Path("/Volumes/ihv-studio-ext/IHV-UPLOAD"),
        Path("/Volumes/ihv-studio-ext/IHV"),
    )

    monkeypatch.setenv("IHV_NEXTCLOUD_ROOTS", "/a:/b")
    assert watchdog_contracts.WatchdogConfig.from_environment().nextcloud_roots == (
        Path("/a"),
        Path("/b"),
    )
