"""Contracts for the minute-level Mac Studio archive watchdog."""

from __future__ import annotations

from collections import namedtuple
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from urllib.request import Request

import pytest

from dashboard.chirpstack.local_archive import (
    watchdog,
    watchdog_checks,
    watchdog_compose_checks,
    watchdog_contracts,
)


ROOT = Path(__file__).resolve().parents[1]


def _config(tmp_path: Path) -> watchdog.WatchdogConfig:
    return watchdog.WatchdogConfig(
        compose_directory=tmp_path,
        compose_files=(tmp_path / "docker-compose.yml",),
        qos_cutoff="2026-08-21T05:12:20Z",
        receipt_max_age_seconds=180,
        backlog_max_age_seconds=300,
        backlog_max_count=300,
        disk_max_percent=85,
        command_timeout_seconds=15,
        observation_state_file=tmp_path / "observations.json",
        alert_state_file=tmp_path / "alerts.json",
        nightly_upload_state_file=tmp_path / "nightly-upload-state.json",
        nightly_upload_reconcile_max_age_seconds=900,
        nightly_upload_max_age_seconds=129_600,
        nextcloud_unsorted_root=tmp_path / "_unsorted",
        nextcloud_temp_audit_state_file=tmp_path / "nextcloud-temp-audit.json",
        nextcloud_temp_audit_interval_seconds=21_600,
        nextcloud_temp_orphan_age_seconds=86_400,
        heartbeat_url="https://heartbeat.example.test/watchdog",
        heartbeat_token="heartbeat-secret",
        heartbeat_timeout_seconds=15,
    )


def _snapshot(**overrides: float | int) -> dict[str, float | int]:
    values: dict[str, float | int] = {
        "application_age_seconds": 10,
        "gateway_age_seconds": 12,
        "application_qos0_after_cutoff": 0,
        "gateway_qos0_after_cutoff": 0,
        "pending": 0,
        "in_progress": 14,
        "blocked": 0,
        "outstanding": 14,
        "oldest_outstanding_age_seconds": 3,
    }
    values.update(overrides)
    return values


def test_receipt_qos_and_backlog_checks_accept_healthy_snapshot(tmp_path: Path) -> None:
    config = _config(tmp_path)
    snapshot = _snapshot()

    checks = (
        watchdog_compose_checks.receipt_check(snapshot, "application", 180),
        watchdog_compose_checks.receipt_check(snapshot, "gateway", 180),
        watchdog_compose_checks.qos_check(snapshot, config.qos_cutoff),
        watchdog_compose_checks.backlog_check(snapshot, config),
    )

    assert all(check.ok for check in checks)
    assert checks[-1].details["in_progress"] == 14


def test_receipt_freshness_uses_evaluation_clock_for_concurrent_inserts() -> None:
    """A concurrently committed receipt cannot appear newer than the freshness clock."""

    sql = watchdog_compose_checks.DATABASE_SNAPSHOT_SQL

    assert sql.count("clock_timestamp() - max(captured_at)") == 2
    assert "now() - max(captured_at)" not in sql


@pytest.mark.parametrize(
    ("snapshot", "failed_name"),
    [
        (_snapshot(application_age_seconds=181), "application-receipt-freshness"),
        (_snapshot(gateway_age_seconds=181), "gateway-receipt-freshness"),
        (_snapshot(gateway_age_seconds=-1), "gateway-receipt-freshness"),
        (_snapshot(application_qos0_after_cutoff=1), "post-rollout-qos"),
        (_snapshot(gateway_qos0_after_cutoff=1), "post-rollout-qos"),
        (_snapshot(blocked=1), "delivery-backlog"),
        (_snapshot(outstanding=301), "delivery-backlog"),
        (_snapshot(oldest_outstanding_age_seconds=301), "delivery-backlog"),
    ],
)
def test_data_checks_reject_stale_qos0_and_backlog(
    tmp_path: Path,
    snapshot: dict[str, float | int],
    failed_name: str,
) -> None:
    config = _config(tmp_path)
    checks = (
        watchdog_compose_checks.receipt_check(snapshot, "application", 180),
        watchdog_compose_checks.receipt_check(snapshot, "gateway", 180),
        watchdog_compose_checks.qos_check(snapshot, config.qos_cutoff),
        watchdog_compose_checks.backlog_check(snapshot, config),
    )

    assert failed_name in {check.name for check in checks if not check.ok}


def test_service_and_bridge_checks_cover_both_brokers(tmp_path: Path) -> None:
    config = _config(tmp_path)
    services = {
        "mosquitto": {"State": {"Running": True, "Status": "running"}},
        "mosquitto-archive": {"State": {"Running": False, "Status": "exited"}},
    }

    primary = watchdog_compose_checks.service_check(
        services, "mosquitto", "primary-broker-process"
    )
    private = watchdog_compose_checks.service_check(
        services, "mosquitto-archive", "private-broker-process"
    )
    bridge = watchdog_compose_checks.bridge_check(config, _StaticRunner("1"))

    assert primary.ok
    assert not private.ok
    assert bridge.ok
    assert "ihv-archive-bridge/state" in bridge.details["topic"]


def test_database_snapshot_embeds_only_validated_qos_cutoff(tmp_path: Path) -> None:
    config = _config(tmp_path)
    runner = _StaticRunner('{"application_age_seconds": 1}')

    assert watchdog_compose_checks.database_snapshot(config, runner) == {
        "application_age_seconds": 1
    }
    command = runner.commands[0]
    assert "__QOS_CUTOFF__" not in command[-1]
    assert config.qos_cutoff in command[-1]


def test_watchdog_config_retains_its_timezone_diagnostic(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep the environment name around the repository strict-time parser."""

    monkeypatch.setenv("IHV_ARCHIVE_QOS_CUTOFF", "2026-08-21T05:12:20")

    with pytest.raises(
        ValueError,
        match="^IHV_ARCHIVE_QOS_CUTOFF must include a timezone$",
    ):
        watchdog.WatchdogConfig.from_environment()


def test_restart_check_records_baseline_then_detects_only_increases() -> None:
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


def test_disk_check_covers_host_broker_and_postgres_storage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config(tmp_path)
    DiskUsage = namedtuple("DiskUsage", "total used free")
    monkeypatch.setattr(
        watchdog_checks.shutil,
        "disk_usage",
        lambda _path: DiskUsage(100, 40, 60),
    )
    runner = _StaticRunner(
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

    config = _config(tmp_path)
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


def test_nextcloud_temp_audit_is_cached_and_alerts_on_aged_chunks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keep the expensive tree scan periodic while retaining its alert state each minute."""

    config = _config(tmp_path)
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

    config = _config(tmp_path)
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

    config = _config(tmp_path)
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

    config = _config(tmp_path)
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

    config = _config(tmp_path)
    monkeypatch.setattr(watchdog_checks, "_upload_bisync_is_running", lambda: True)

    result = watchdog_checks._nextcloud_temp_file_check(config)

    assert result.ok
    assert result.details == {"deferred": True, "reason": "upload-bisync-active"}
    assert not config.nextcloud_temp_audit_state_file.exists()


def test_main_emits_every_check_to_transition_alert_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config(tmp_path)
    checks = [watchdog_contracts.CheckResult("mqtt-bridge", True, "connected", {})]
    sent: list[watchdog_contracts.CheckResult] = []
    monkeypatch.setattr(watchdog.WatchdogConfig, "from_environment", lambda: config)
    monkeypatch.setenv("FAILURE_ALERT_STATE_BACKEND", "test-value")
    monkeypatch.setenv("FAILURE_ALERT_NOTIFICATIONS_ENABLED", "test-value")
    monkeypatch.setenv("SEND_RECOVERY_ALERTS", "test-value")
    monkeypatch.setenv("POD_NAME", "test-mac")
    monkeypatch.setenv("ALERT_EMAIL_SUBJECT_PREFIX", "[test]")
    monkeypatch.setattr(
        watchdog.k8s_failure_alert_smtp,
        "missing_required_environment",
        lambda: [],
    )
    monkeypatch.setattr(watchdog, "_collect_checks", lambda *_args: checks)
    monkeypatch.setattr(watchdog, "_send_check", lambda _config, check: sent.append(check))
    monkeypatch.setattr(
        watchdog,
        "_publish_heartbeat",
        lambda _config, _checks: watchdog_contracts.CheckResult(
            "external-heartbeat", True, "accepted", {}
        ),
    )

    assert watchdog.main([]) == 0
    assert [check.name for check in sent] == ["watchdog-runtime", "mqtt-bridge"]
    assert all(check.ok for check in sent)


def test_delivery_validation_delegates_the_labeled_pair(monkeypatch) -> None:
    """Retain watchdog alert identity and diagnostics while using the shared pair owner."""

    captured: dict[str, object] = {}

    def capture_pair(failure, recovery, **details) -> int:
        captured.update(failure=failure, recovery=recovery, details=details)
        return 5

    monkeypatch.setattr(watchdog, "_send_delivery_validation_pair", capture_pair)

    assert watchdog._validate_alert_delivery() == 5
    failure = captured["failure"]
    recovery = captured["recovery"]
    assert isinstance(failure, watchdog.AlertTransition)
    assert isinstance(recovery, watchdog.AlertTransition)
    assert (failure.status, recovery.status) == ("failing", "ok")
    assert failure.resource_type == "chirpstack-archive-watchdog"
    assert failure.resource_name == recovery.resource_name == "alert-delivery-validation"
    assert captured["details"] == {
        "failure_details": {
            "name": "alert-delivery-validation",
            "ok": False,
            "summary": "intentional watchdog failure/recovery email-path validation",
            "details": {"synthetic": True},
        },
        "recovery_details": {
            "name": "alert-delivery-validation",
            "ok": True,
            "summary": "intentional watchdog email-path validation recovered",
            "details": {"synthetic": True},
        },
    }


def test_heartbeat_publishes_bounded_health_without_exposing_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config(tmp_path)
    requests: list[Request] = []

    class Response:
        status = 204

        def __enter__(self) -> "Response":
            return self

        def __exit__(self, *_args: object) -> None:
            return None

    def open_request(request: Request, *, timeout: int) -> Response:
        requests.append(request)
        assert timeout == 15
        return Response()

    monkeypatch.setattr(watchdog.urllib.request, "urlopen", open_request)
    result = watchdog._publish_heartbeat(
        config,
        [watchdog_contracts.CheckResult("mqtt-bridge", False, "down", {"secret": "omit"})],
    )

    request = requests[0]
    assert isinstance(request.data, bytes)
    payload = __import__("json").loads(request.data)
    assert result.ok
    assert payload["watchdogId"] == "chirpstack-archive"
    assert payload["healthy"] is False
    assert payload["failedChecks"] == ["mqtt-bridge"]
    assert b"heartbeat-secret" not in request.data
    assert request.headers["Authorization"] == "Bearer heartbeat-secret"


def test_launchagent_and_deployer_contract() -> None:
    plist = (
        ROOT / "dashboard/chirpstack/local_archive/com.ihv.chirpstack-archive-watchdog.plist"
    ).read_text(encoding="utf-8")
    deployer_path = ROOT / "dashboard/chirpstack/deploy_local_archive_watchdog.sh"
    deployer = deployer_path.read_text(encoding="utf-8")
    runner = (ROOT / "dashboard/chirpstack/local_archive/run_watchdog.sh").read_text(
        encoding="utf-8"
    )
    asset_owner = (ROOT / "scripts/failure_logging_asset_paths.sh").read_text(encoding="utf-8")

    assert "<integer>60</integer>" in plist
    assert "RunAtLoad" in plist
    assert deployer_path.stat().st_mode & 0o111
    assert "IHV_CHIRPSTACK_SSH_HOST:-ihv-mac-studio}" in deployer
    assert "IHV_CHIRPSTACK_SSH_BIND_ADDRESS" in deployer
    assert "ihv-prometheus-email-smtp" in deployer
    assert "map-sensor-ingestion-runtime" in deployer
    assert "IHV_ARCHIVE_HEARTBEAT_TOKEN" in deployer
    assert '"IHV_NIGHTLY_UPLOAD_RECONCILE_MAX_AGE_SECONDS": "900"' in deployer
    assert '"IHV_NEXTCLOUD_TEMP_AUDIT_INTERVAL_SECONDS": "21600"' in deployer
    assert '"IHV_NEXTCLOUD_TEMP_ORPHAN_AGE_SECONDS": "86400"' in deployer
    assert "dashboard/chirpstack/local_archive/watchdog_checks.py" in deployer
    assert "dashboard/chirpstack/local_archive/watchdog_compose_checks.py" in deployer
    assert "dashboard/chirpstack/local_archive/watchdog_contracts.py" in deployer
    assert "dashboard/chirpstack/local_archive/compose_commands.py" in deployer
    assert "dashboard/chirpstack/local_archive/nextcloud_temp_audit.py" in deployer
    assert "scripts/nextcloud_temp_files.py" in deployer
    assert "scripts/time_helpers.py" in deployer
    assert "chmod 600" in deployer
    assert "%q || true; uid=$(id -u)" in deployer
    assert "failure_alert_asset_paths" in deployer
    assert "scripts/environment.py" in asset_owner
    assert "scripts/json_helpers.py" in asset_owner
    assert "docker compose" not in deployer
    assert "PYTHONPATH" in runner
    assert 'source "$watchdog_env"' in runner
    assert not hasattr(watchdog, "_positive_float")
    assert not hasattr(watchdog, "_parse_timestamp")
    assert not hasattr(watchdog, "_write_json_object")
    assert not hasattr(watchdog, "CheckResult")
    assert not hasattr(watchdog, "collect_checks")
    assert not hasattr(watchdog_checks, "CheckResult")
    assert not hasattr(watchdog_checks, "DATABASE_SNAPSHOT_SQL")
    assert not hasattr(watchdog_checks, "service_check")
    assert not hasattr(watchdog_compose_checks, "compose_command")
    assert watchdog_checks.__all__ == ["collect_checks"]
    assert watchdog_contracts.__all__ == [
        "CheckResult",
        "CommandExecutor",
        "WatchdogCheckConfig",
    ]


class _StaticRunner:
    def __init__(self, output: str) -> None:
        self.output = output
        self.commands: list[list[str]] = []

    def run(self, command: Sequence[str]) -> str:
        self.commands.append(list(command))
        return self.output
