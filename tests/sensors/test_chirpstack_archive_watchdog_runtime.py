"""Contracts for the archive watchdog command, heartbeat, and deployment."""

from __future__ import annotations

from collections import namedtuple
from collections.abc import Sequence
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from urllib.request import Request

import pytest

from sensors.chirpstack.local_archive import (
    watchdog,
    watchdog_checks,
    watchdog_compose_checks,
    watchdog_contracts,
    watchdog_state_checks,
)
from tests.support.chirpstack_watchdog_test_support import watchdog_config

ROOT = Path(__file__).resolve().parents[2]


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
    asset_owner = (ROOT / "k8s/failure_logging/failure_logging_asset_paths.sh").read_text(
        encoding="utf-8"
    )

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
    assert "sensors/chirpstack/local_archive/watchdog_state_checks.py" in deployer
    assert "sensors/chirpstack/local_archive/watchdog_compose_checks.py" in deployer
    assert "sensors/chirpstack/local_archive/watchdog_contracts.py" in deployer
    assert "sensors/chirpstack/local_archive/compose_commands.py" in deployer
    assert "sensors/chirpstack/local_archive/nextcloud_temp_audit.py" in deployer
    assert "storage/diagnostics/nextcloud_temp_files.py" in deployer
    assert "common/values/time_helpers.py" in deployer
    assert "chmod 600" in deployer
    assert "%q || true; uid=$(id -u)" in deployer
    assert "failure_alert_asset_paths" in deployer
    assert "common/config/environment.py" in asset_owner
    assert "common/io/json_helpers.py" in asset_owner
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


def test_deployer_pairs_private_archive_settings_without_enabling_notifications(
    tmp_path: Path,
) -> None:
    """Generate the real environment with the existing token and keep routine mail disabled."""
    import base64
    import shlex
    import subprocess
    import sys

    deployer = (ROOT / "sensors/chirpstack/deploy_local_archive_watchdog.sh").read_text()
    program = deployer.split("<<'PY'\n", 1)[1].split("\nPY\n", 1)[0]
    keys = (
        "SMTP_HOST",
        "SMTP_PORT",
        "SMTP_SECURITY",
        "SMTP_USERNAME",
        "SMTP_PASSWORD",
        "SMTP_FROM",
        "ALERT_EMAIL_TO",
    )
    smtp = tmp_path / "smtp.json"
    heartbeat = tmp_path / "heartbeat.json"
    output = tmp_path / "watchdog.env"
    smtp.write_text(
        json.dumps({"data": {key: base64.b64encode(key.encode()).decode() for key in keys}})
    )
    heartbeat.write_text(
        json.dumps(
            {
                "data": {
                    "SENSOR_INGESTION_TOKEN": base64.b64encode(
                        b"private-fixture-token"
                    ).decode()
                }
            }
        )
    )
    result = subprocess.run(
        [sys.executable, "-", str(smtp), str(heartbeat), str(output), "2026-10-20T00:00:00Z"],
        input=program,
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout == result.stderr == ""
    environment = dict(line.split("=", 1) for line in output.read_text().splitlines())
    environment = {key: shlex.split(value)[0] for key, value in environment.items()}
    assert (
        environment["FAILURE_ALERT_AUDIT_TOKEN"]
        == environment["IHV_ARCHIVE_HEARTBEAT_TOKEN"]
        == "private-fixture-token"
    )
    assert environment["FAILURE_ALERT_AUDIT_URL"] == (
        "https://map-ihv-cenic.nrp-nautilus.io/alert-delivery-audit?event=alert_delivery"
    )
    assert environment["FAILURE_ALERT_AUDIT_REQUIRED"] == "1"
    assert environment["FAILURE_ALERT_NOTIFICATIONS_ENABLED"] == "0"


def test_state_checks_have_one_direct_owner() -> None:
    """Keep state policy out of the host collector and deploy both focused owners."""

    for name in (
        "load_state",
        "pid_is_alive",
        "nightly_upload_check",
        "archive_backup_check",
        "companion_backup_check",
        "checksum_audit_check",
    ):
        assert callable(getattr(watchdog_state_checks, name))
        assert not hasattr(watchdog_checks, name)
    for name in (
        "_load_json_object",
        "_pid_is_alive",
        "_nightly_upload_check",
        "_archive_backup_check",
        "_companion_backup_check",
        "_checksum_audit_check",
    ):
        assert not hasattr(watchdog_checks, name)
    for module in (watchdog_checks, watchdog_state_checks):
        assert len(Path(module.__file__).read_text(encoding="utf-8").splitlines()) < 500


def test_collector_preserves_order_and_private_restart_observations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Execute the composed checks in alert order and persist restart identity privately."""

    config = watchdog_config(tmp_path)
    services = {
        service: {"Id": service, "RestartCount": 2, "State": {"Running": True}}
        for service in watchdog_compose_checks.MONITORED_SERVICES
    }
    snapshot = {
        "application_age_seconds": 10,
        "gateway_age_seconds": 20,
        "application_qos0_after_cutoff": 0,
        "gateway_qos0_after_cutoff": 0,
        "pending": 0,
        "in_progress": 0,
        "blocked": 0,
        "outstanding": 0,
        "oldest_outstanding_age_seconds": 0,
    }
    monkeypatch.setattr(watchdog_compose_checks, "inspect_services", lambda *_args: services)
    monkeypatch.setattr(watchdog_compose_checks, "database_snapshot", lambda *_args: snapshot)
    monkeypatch.setattr(watchdog_checks, "_upload_bisync_is_running", lambda: True)
    DiskUsage = namedtuple("DiskUsage", "total used free")
    monkeypatch.setattr(
        watchdog_checks.shutil, "disk_usage", lambda _path: DiskUsage(100, 40, 60)
    )

    class Runner:
        """Return the remaining bridge and disk command observations."""

        def run(self, command: Sequence[str]) -> str:
            """Keep bridge output separate from the container disk output."""
            if "mosquitto_sub" in command:
                return "1"
            return "Filesystem Capacity\nvol 40%"

    config.observation_state_file.write_text("{invalid", encoding="utf-8")
    checks = watchdog_checks.collect_checks(config, Runner())
    assert [check.name for check in checks] == [
        "primary-broker-process",
        "private-broker-process",
        "archive-consumer-process",
        "replay-worker-process",
        "mqtt-bridge",
        "application-receipt-freshness",
        "gateway-receipt-freshness",
        "post-rollout-qos",
        "delivery-backlog",
        "container-restarts",
        "disk-utilization",
        "nextcloud-temp-files",
        "nightly-upload",
        "archive-backup",
        "core-backup",
        "service-state-backup",
        "checksum-audit",
    ]
    assert [check.ok for check in checks] == [True] * 13 + [False] * 4
    assert checks[9].details["baseline"] is True
    observations = json.loads(config.observation_state_file.read_text(encoding="utf-8"))
    assert observations["version"] == 1
    assert observations["restart_counts"] == {service: 2 for service in services}
    assert observations["container_ids"] == {service: service for service in services}
    assert config.observation_state_file.stat().st_mode & 0o777 == 0o600
    assert config.observation_state_file.parent.stat().st_mode & 0o777 == 0o700
    steady = watchdog_checks.collect_checks(config, Runner())
    assert steady[9].ok and steady[9].details["baseline"] is False


def test_declared_deployment_bundle_imports_without_repository_sources(tmp_path: Path) -> None:
    """Import the shipped watchdog closure without a full checkout on the module path."""

    deployer = (ROOT / "sensors/chirpstack/deploy_local_archive_watchdog.sh").read_text(
        encoding="utf-8"
    )
    assets = re.findall(r"^  ((?:sensors|common|storage)/\S+) \\$", deployer, re.MULTILINE)
    alert_assets = subprocess.run(
        [
            "bash",
            "-c",
            (
                "source k8s/failure_logging/failure_logging_asset_paths.sh; failure_alert_"
                "asset_paths"
            ),
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        timeout=15,
    ).stdout.splitlines()
    bundle = tmp_path / "bundle"
    for relative_path in set(assets + alert_assets):
        destination = bundle / relative_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative_path, destination)
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            "import sys; sys.path.insert(0, sys.argv[1]); "
            "from sensors.chirpstack.local_archive import watchdog, watchdog_checks, "
            "watchdog_state_checks; "
            "assert watchdog_checks.watchdog_state_checks is watchdog_state_checks; "
            "print('watchdog bundle ready')",
            str(bundle),
        ],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.stdout.strip() == "watchdog bundle ready"
