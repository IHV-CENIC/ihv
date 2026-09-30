"""Contracts for the archive watchdog command, heartbeat, and deployment."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.request import Request

import pytest

from sensors.chirpstack.local_archive import (
    watchdog,
    watchdog_checks,
    watchdog_compose_checks,
    watchdog_contracts,
)
from tests.chirpstack_watchdog_test_support import watchdog_config

ROOT = Path(__file__).resolve().parents[1]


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


def test_main_emits_every_check_to_transition_alert_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Send the runtime check and every collected check through the shared alert path."""

    config = watchdog_config(tmp_path)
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
        "_publish_heartbeats",
        lambda _config, _checks: (
            watchdog_contracts.CheckResult("archive-backup-heartbeat", True, "accepted", {}),
            watchdog_contracts.CheckResult("external-heartbeat", True, "accepted", {}),
        ),
    )

    assert watchdog.main([]) == 0
    assert [check.name for check in sent] == ["watchdog-runtime", "mqtt-bridge"]
    assert all(check.ok for check in sent)


def test_heartbeat_publishes_bounded_health_without_exposing_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Publish the failed check names to the heartbeat and keep the token out of the body."""

    config = watchdog_config(tmp_path)
    requests: list[Request] = []

    class Response:
        """Give the accepted heartbeat response shape used by urllib."""

        status = 204

        def __enter__(self) -> "Response":
            """Return this response as its own context manager."""
            return self

        def __exit__(self, *_args: object) -> None:
            """Leave the context without suppressing an exception."""
            return None

    def open_request(request: Request, *, timeout: int) -> Response:
        """Record the heartbeat request and confirm its bounded timeout."""

        requests.append(request)
        assert timeout == 15
        return Response()

    monkeypatch.setattr(watchdog.urllib.request, "urlopen", open_request)
    result = watchdog._publish_heartbeats(
        config,
        [
            watchdog_contracts.CheckResult("mqtt-bridge", False, "down", {"secret": "omit"}),
            watchdog_contracts.CheckResult("archive-backup", True, "fresh", {}),
            watchdog_contracts.CheckResult("core-backup", True, "fresh", {}),
            watchdog_contracts.CheckResult("service-state-backup", True, "fresh", {}),
        ],
    )

    assert len(requests) == 2
    backup, aggregate = [json.loads(request.data) for request in requests]
    assert all(item.ok for item in result)
    assert backup["watchdogId"] == "chirpstack-archive-backup"
    assert backup["healthy"] is True
    assert backup["failedChecks"] == []
    assert aggregate["watchdogId"] == "chirpstack-archive"
    assert aggregate["healthy"] is False
    assert aggregate["failedChecks"] == ["mqtt-bridge"]
    for request in requests:
        assert isinstance(request.data, bytes)
        assert b"heartbeat-secret" not in request.data
        assert request.headers["Authorization"] == "Bearer heartbeat-secret"


def test_backup_heartbeat_fails_when_a_receipt_check_is_not_collected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A missing companion check must not appear as a healthy backup heartbeat."""

    requests: list[Request] = []

    class Response:
        status = 204

        def __enter__(self) -> "Response":
            return self

        def __exit__(self, *_args: object) -> None:
            return None

    def open_request(request: Request, *, timeout: int) -> Response:
        requests.append(request)
        return Response()

    monkeypatch.setattr(watchdog.urllib.request, "urlopen", open_request)
    watchdog._publish_heartbeats(
        watchdog_config(tmp_path),
        [watchdog_contracts.CheckResult("archive-backup", True, "fresh", {})],
    )
    backup = json.loads(requests[0].data)
    assert backup["healthy"] is False
    assert backup["failedChecks"] == ["core-backup", "service-state-backup"]


def test_backup_failure_has_its_own_heartbeat(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keep backup failure visible when another archive check already fails."""

    requests: list[Request] = []

    class Response:
        status = 204

        def __enter__(self) -> "Response":
            return self

        def __exit__(self, *_args: object) -> None:
            return None

    def open_request(request: Request, *, timeout: int) -> Response:
        requests.append(request)
        return Response()

    monkeypatch.setattr(watchdog.urllib.request, "urlopen", open_request)
    result = watchdog._publish_heartbeats(
        watchdog_config(tmp_path),
        [
            watchdog_contracts.CheckResult("checksum-audit", False, "overdue", {}),
            watchdog_contracts.CheckResult("archive-backup", False, "failed", {}),
            watchdog_contracts.CheckResult("core-backup", False, "stale", {}),
            watchdog_contracts.CheckResult("service-state-backup", True, "fresh", {}),
        ],
    )
    payloads = [json.loads(request.data) for request in requests]
    assert not payloads[0]["healthy"]
    assert payloads[0]["failedChecks"] == ["archive-backup", "core-backup"]
    assert payloads[1]["failedChecks"] == ["checksum-audit", "archive-backup", "core-backup"]
    assert all(item.ok for item in result)


def test_backup_heartbeat_transport_failure_fails_aggregate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Report a backup heartbeat publish failure through the aggregate heartbeat."""

    requests: list[Request] = []

    class Response:
        status = 204

        def __enter__(self) -> "Response":
            return self

        def __exit__(self, *_args: object) -> None:
            return None

    def open_request(request: Request, *, timeout: int) -> Response:
        requests.append(request)
        if len(requests) == 1:
            raise TimeoutError("backup heartbeat timeout")
        return Response()

    monkeypatch.setattr(watchdog.urllib.request, "urlopen", open_request)
    backup, aggregate = watchdog._publish_heartbeats(
        watchdog_config(tmp_path),
        [watchdog_contracts.CheckResult("archive-backup", True, "fresh", {})],
    )
    assert not backup.ok
    assert aggregate.ok
    assert json.loads(requests[1].data)["failedChecks"] == ["archive-backup-heartbeat"]


def test_launchagent_and_deployer_contract() -> None:
    """Keep the LaunchAgent, deployer, and runner in step.

    They must agree on the one-minute schedule, the staged Python assets, the
    secret handling, and which module owns each check helper.
    """

    plist = (
        ROOT / "sensors/chirpstack/local_archive/com.ihv.chirpstack-archive-watchdog.plist"
    ).read_text(encoding="utf-8")
    deployer_path = ROOT / "sensors/chirpstack/deploy_local_archive_watchdog.sh"
    deployer = deployer_path.read_text(encoding="utf-8")
    runner = (ROOT / "sensors/chirpstack/local_archive/run_watchdog.sh").read_text(
        encoding="utf-8"
    )
    asset_owner = (ROOT / "k8s/failure_logging_asset_paths.sh").read_text(encoding="utf-8")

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
    assert "sensors/chirpstack/local_archive/watchdog_checks.py" in deployer
    assert "sensors/chirpstack/local_archive/watchdog_compose_checks.py" in deployer
    assert "sensors/chirpstack/local_archive/watchdog_contracts.py" in deployer
    assert "sensors/chirpstack/local_archive/compose_commands.py" in deployer
    assert "sensors/chirpstack/local_archive/nextcloud_temp_audit.py" in deployer
    assert "storage/nextcloud_temp_files.py" in deployer
    assert "common/time_helpers.py" in deployer
    assert "chmod 600" in deployer
    assert "%q || true; uid=$(id -u)" in deployer
    assert "failure_alert_asset_paths" in deployer
    assert "common/environment.py" in asset_owner
    assert "common/json_helpers.py" in asset_owner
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
