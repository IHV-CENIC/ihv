"""Contracts for the archive watchdog host, restart, disk, and Nextcloud checks."""

from __future__ import annotations

from collections import namedtuple
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import subprocess

import pytest

from sensors.chirpstack.local_archive import watchdog_checks, watchdog_state_checks
from tests.support.chirpstack_watchdog_test_support import StaticRunner, watchdog_config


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


def test_nextcloud_temp_audit_defers_while_nightly_upload_uses_tree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Avoid a full external-tree walk while rclone is reading the same source."""

    config = watchdog_config(tmp_path)
    monkeypatch.setattr(watchdog_state_checks, "pid_is_alive", lambda _pid: True)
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
    monkeypatch.setattr(watchdog_state_checks, "pid_is_alive", lambda _pid: False)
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
