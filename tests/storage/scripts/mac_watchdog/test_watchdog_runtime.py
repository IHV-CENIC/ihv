"""Contracts for the archive watchdog command, heartbeat, and deployment."""

from __future__ import annotations

from dataclasses import replace

from collections import namedtuple
from collections.abc import Sequence
import json
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.request import Request

import pytest

from k8s.failure_logging.failure_logging_runtime import asset_inventory
from k8s.monitoring import monitor_checks
from storage.scripts.mac_watchdog import (
    watchdog,
    watchdog_checks,
    watchdog_compose_checks,
    watchdog_contracts,
    watchdog_delivery_checks,
    watchdog_nextcloud_audit,
    watchdog_state_checks,
)
from sensors.chirpstack.local_archive.schema import SINKS
from ingestion.sensors.api_watchdog import METRIC_WATCHDOG_IDS
from tests.support.mac_watchdog_test_support import watchdog_config
from tests.support.http_response_support import FakeHTTPResponse
from tests.support.remote_mac_deploy_support import (
    TOKEN,
    ToolCall,
    environment_lines,
    remote_argv,
    run_deployer,
    synced_paths,
    write_alert_secrets,
)

ROOT = Path(__file__).resolve().parents[4]
WATCHDOG_DEPLOYER = "storage/macos/deploy_mac_watchdog.sh"


def _deploy_watchdog(tmp_path: Path) -> list[ToolCall]:
    """Run the watchdog deployer against stand-ins and return its tool calls."""

    write_alert_secrets(
        tmp_path,
        "nrp-thingsboard/ihv-prometheus-email-smtp",
        "ihv-cenic/map-sensor-ingestion-runtime",
    )
    result, calls = run_deployer(
        WATCHDOG_DEPLOYER,
        tmp_path,
        environment={
            "IHV_ARCHIVE_QOS_CUTOFF": "2026-10-20T00:00:00Z",
            "IHV_CHIRPSTACK_SSH_BIND_ADDRESS": "192.0.2.8",
        },
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.endswith("without restarting ChirpStack or either broker.\n")
    return calls


def test_watchdog_config_retains_its_timezone_diagnostic(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep the environment name around the repository strict-time parser."""

    monkeypatch.setenv("IHV_ARCHIVE_QOS_CUTOFF", "2026-08-21T05:12:20")

    with pytest.raises(
        ValueError,
        match="^IHV_ARCHIVE_QOS_CUTOFF must include a timezone$",
    ):
        watchdog_contracts.WatchdogConfig.from_environment()


def test_main_emits_every_check_to_transition_alert_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Send the runtime check and every collected check through the shared alert path."""

    config = watchdog_config(tmp_path)
    checks = [monitor_checks.CheckResult("mqtt-bridge", True, "connected", {})]
    sent: list[monitor_checks.CheckResult] = []
    monkeypatch.setattr(watchdog_contracts.WatchdogConfig, "from_environment", lambda: config)
    monkeypatch.setenv("FAILURE_ALERT_STATE_BACKEND", "test-value")
    monkeypatch.setenv("FAILURE_ALERT_NOTIFICATIONS_ENABLED", "test-value")
    monkeypatch.setenv("SEND_RECOVERY_ALERTS", "test-value")
    monkeypatch.setenv("POD_NAME", "test-mac")
    monkeypatch.setenv("ALERT_EMAIL_SUBJECT_PREFIX", "[test]")
    monkeypatch.setattr(
        watchdog.smtp,
        "missing_required_environment",
        lambda: [],
    )
    monkeypatch.setattr(watchdog, "_collect_checks", lambda *_args: checks)
    monkeypatch.setattr(watchdog, "_send_check", lambda _config, check: sent.append(check))
    monkeypatch.setattr(
        watchdog,
        "_publish_heartbeats",
        lambda _config, _checks: (
            monitor_checks.CheckResult("archive-backup-heartbeat", True, "accepted", {}),
            monitor_checks.CheckResult("external-heartbeat", True, "accepted", {}),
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

    def open_request(request: Request, *, timeout: int) -> FakeHTTPResponse:
        """Record the heartbeat request and confirm its bounded timeout."""

        requests.append(request)
        assert timeout == 15
        return FakeHTTPResponse(status=204)

    monkeypatch.setattr(watchdog.urllib.request, "urlopen", open_request)
    result = watchdog._publish_heartbeats(
        config,
        [
            monitor_checks.CheckResult("mqtt-bridge", False, "down", {"secret": "omit"}),
            monitor_checks.CheckResult("archive-backup", True, "fresh", {}),
            monitor_checks.CheckResult("core-backup", True, "fresh", {}),
            monitor_checks.CheckResult("service-state-backup", True, "fresh", {}),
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
    assert aggregate["failures"] == [
        {"name": "mqtt-bridge", "summary": "down", "exitCode": None}
    ]
    assert {backup["watchdogId"], aggregate["watchdogId"]} == set(METRIC_WATCHDOG_IDS)
    for request in requests:
        assert isinstance(request.data, bytes)
        assert b"heartbeat-secret" not in request.data
        assert request.headers["Authorization"] == "Bearer heartbeat-secret"


def test_backup_heartbeat_fails_when_a_receipt_check_is_not_collected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A missing companion check must not appear as a healthy backup heartbeat."""

    requests: list[Request] = []

    def open_request(request: Request, *, timeout: int) -> FakeHTTPResponse:
        requests.append(request)
        return FakeHTTPResponse(status=204)

    monkeypatch.setattr(watchdog.urllib.request, "urlopen", open_request)
    watchdog._publish_heartbeats(
        watchdog_config(tmp_path),
        [monitor_checks.CheckResult("archive-backup", True, "fresh", {})],
    )
    backup = json.loads(requests[0].data)
    assert backup["healthy"] is False
    assert backup["failedChecks"] == ["core-backup", "service-state-backup"]


def test_backup_failure_has_its_own_heartbeat(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keep backup failure visible when another archive check already fails."""

    requests: list[Request] = []

    def open_request(request: Request, *, timeout: int) -> FakeHTTPResponse:
        requests.append(request)
        return FakeHTTPResponse(status=204)

    monkeypatch.setattr(watchdog.urllib.request, "urlopen", open_request)
    result = watchdog._publish_heartbeats(
        watchdog_config(tmp_path),
        [
            monitor_checks.CheckResult("checksum-audit", False, "overdue", {}),
            monitor_checks.CheckResult("archive-backup", False, "x" * 400, {"exit_code": 3}),
            monitor_checks.CheckResult("core-backup", False, "stale", {"exit_code": True}),
            monitor_checks.CheckResult("service-state-backup", True, "fresh", {}),
        ],
    )
    payloads = [json.loads(request.data) for request in requests]
    assert not payloads[0]["healthy"]
    assert payloads[0]["failedChecks"] == ["archive-backup", "core-backup"]
    assert payloads[1]["failedChecks"] == ["checksum-audit", "archive-backup", "core-backup"]
    assert payloads[0]["failures"] == [
        {"name": "archive-backup", "summary": "x" * 300, "exitCode": 3},
        {"name": "core-backup", "summary": "stale", "exitCode": None},
    ]
    assert all(item.ok for item in result)


def _failing_posts(
    monkeypatch: pytest.MonkeyPatch, failed: set[int]
) -> tuple[list[Request], list[float]]:
    """Make the posts with the given numbers (from 1) time out, and record each pause."""

    requests: list[Request] = []
    pauses: list[float] = []

    def open_request(request: Request, *, timeout: int) -> FakeHTTPResponse:
        requests.append(request)
        if len(requests) in failed:
            raise TimeoutError("heartbeat timeout")
        return FakeHTTPResponse(status=204)

    monkeypatch.setattr(watchdog.urllib.request, "urlopen", open_request)
    monkeypatch.setattr(watchdog.time, "sleep", pauses.append)
    return requests, pauses


def test_a_heartbeat_post_that_times_out_once_is_sent_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One timeout of the backup post is sent again, so the aggregate stays healthy."""

    requests, pauses = _failing_posts(monkeypatch, {1})
    backup, aggregate = watchdog._publish_heartbeats(
        watchdog_config(tmp_path),
        [monitor_checks.CheckResult("archive-backup", True, "fresh", {})],
    )
    assert backup.ok and backup.details["attempts"] == 2
    assert aggregate.ok and aggregate.details["attempts"] == 1
    assert pauses == [watchdog._HEARTBEAT_RETRY_SECONDS]
    assert len(requests) == 3
    assert requests[0].data == requests[1].data
    assert json.loads(requests[2].data)["failedChecks"] == []


def test_a_failed_heartbeat_post_is_reported_on_its_second_sample_in_a_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A backup post that fails both tries passes once, then fails the aggregate next time."""

    config = watchdog_config(tmp_path)
    checks = [
        monitor_checks.CheckResult(name, True, "fresh", {})
        for name in ("archive-backup", "core-backup", "service-state-backup")
    ]
    requests, _ = _failing_posts(monkeypatch, {1, 2, 4, 5})
    first, first_aggregate = watchdog._publish_heartbeats(config, checks)
    assert first.ok and first.details["failed_samples_in_a_row"] == 1
    assert "reported if the next sample also fails" in first.summary
    assert first_aggregate.ok
    assert json.loads(requests[2].data)["failedChecks"] == []

    second, second_aggregate = watchdog._publish_heartbeats(config, checks)
    assert not second.ok and second.details["failed_samples_in_a_row"] == 2
    assert second_aggregate.ok
    assert json.loads(requests[5].data)["failedChecks"] == ["archive-backup-heartbeat"]
    assert json.loads(config.heartbeat_state_file.read_text()) == {
        "archive-backup-heartbeat": 2,
        "external-heartbeat": 0,
    }


def test_an_accepted_heartbeat_post_clears_its_failed_samples(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An accepted post sets its count back to 0, so the next failure passes once again."""

    config = watchdog_config(tmp_path)
    config.heartbeat_state_file.write_text('{"archive-backup-heartbeat": 1}')
    _failing_posts(monkeypatch, set())
    backup, _ = watchdog._publish_heartbeats(
        config, [monitor_checks.CheckResult("archive-backup", True, "fresh", {})]
    )
    assert backup.ok
    assert json.loads(config.heartbeat_state_file.read_text())["archive-backup-heartbeat"] == 0


def test_a_heartbeat_failure_is_reported_at_once_when_its_state_cannot_be_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A state fault cannot hide a failed post: the first failed sample then fails."""

    config = replace(
        watchdog_config(tmp_path), heartbeat_state_file=tmp_path / "gone" / "h.json"
    )
    _failing_posts(monkeypatch, {1, 2})
    backup, _ = watchdog._publish_heartbeats(
        config, [monitor_checks.CheckResult("archive-backup", True, "fresh", {})]
    )
    assert not backup.ok
    assert "state_error" in backup.details


def test_launchagent_and_deployer_contract() -> None:
    """Keep the LaunchAgent, deployer, and runner in step.

    They must agree on the one-minute schedule, the staged Python assets, the
    secret handling, and which module owns each check helper.
    """

    plist = (ROOT / "storage/macos/com.ihv.chirpstack-archive-watchdog.plist").read_text(
        encoding="utf-8"
    )
    runner = (ROOT / "storage/macos/run-mac-watchdog.sh").read_text(encoding="utf-8")
    asset_owner = (ROOT / "k8s/failure_logging/failure_logging_asset_paths.sh").read_text(
        encoding="utf-8"
    )

    assert "<integer>60</integer>" in plist
    assert "RunAtLoad" in plist
    audit_plist = (ROOT / "storage/macos/com.ihv.nextcloud-temp-audit.plist").read_text(
        encoding="utf-8"
    )
    assert "<integer>300</integer>" in audit_plist
    assert "RunAtLoad" in audit_plist
    assert "/Library/Scripts/ihv/run-nextcloud-temp-audit.sh</string>" in audit_plist
    assert "/Library/Logs/ihv/nextcloud-temp-audit.log</string>" in audit_plist
    assert (
        "  run-nextcloud-temp-audit.sh)\n"
        "    module=storage.scripts.mac_watchdog.watchdog_nextcloud_audit\n"
        "    log_name=nextcloud-temp-audit.log\n" in runner
    )
    assert (
        "  *)\n    module=storage.scripts.mac_watchdog.watchdog\n"
        "    log_name=chirpstack-archive-watchdog.log\n" in runner
    )
    assert "/Library/Logs/ihv/chirpstack-archive-watchdog.log</string>" in plist
    assert "log_dir=${IHV_WATCHDOG_LOG_DIR:-/Users/ihv/Library/Logs/ihv}" in runner
    assert (
        '"$python" -m storage.scripts.mac_watchdog.log_rotation "$log_dir/$log_name" ||\n'
        '  echo "Log rotation failed for $log_dir/$log_name" >&2\n'
        'exec "$python" -m "$module" "$@"' in runner
    )
    assert (ROOT / WATCHDOG_DEPLOYER).stat().st_mode & 0o111
    assert "common/config/environment.py" in asset_owner
    assert "common/io/json_helpers.py" in asset_owner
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
    assert watchdog_nextcloud_audit.__all__ == ["main", "result_check", "run_audit"]
    assert watchdog_contracts.__all__ == ["CommandExecutor", "WatchdogConfig"]


def test_deployer_pairs_private_archive_settings_without_enabling_notifications(
    tmp_path: Path,
) -> None:
    """Send the real environment with the existing token and keep routine mail disabled."""

    calls = _deploy_watchdog(tmp_path)

    assert [call.tool for call in calls] == [
        "kubectl",
        "kubectl",
        "ssh",
        "rsync",
        "ssh",
        "ssh",
    ]
    kubectl_reads = [call.argv for call in calls[:2]]
    assert kubectl_reads == [
        ["-n", "nrp-thingsboard", "get", "secret", "ihv-prometheus-email-smtp", "-o", "json"],
        ["-n", "ihv-cenic", "get", "secret", "map-sensor-ingestion-runtime", "-o", "json"],
    ]
    audit_install, install = calls[-2:]
    assert install.argv[-2] == "ihv@ihv-mac-studio"
    assert "BindAddress=192.0.2.8" in install.argv
    bundle = "/Users/ihv/chirpstack-docker/local-archive/repo"
    # The audit agent installs first, so its preflight writes the result the watchdog reads.
    assert remote_argv(audit_install) == [
        "/bin/sh",
        f"{bundle}/k8s/failure_logging/install_launchagent.sh",
        "/Users/ihv/.config/ihv/chirpstack-watchdog.env",
        f"{bundle}/storage/macos/run-mac-watchdog.sh",
        "/Users/ihv/Library/Scripts/ihv/run-nextcloud-temp-audit.sh",
        f"{bundle}/storage/macos/com.ihv.nextcloud-temp-audit.plist",
        "--run-first",
    ]
    assert audit_install.stdin == install.stdin
    assert remote_argv(install) == [
        "/bin/sh",
        f"{bundle}/k8s/failure_logging/install_launchagent.sh",
        "/Users/ihv/.config/ihv/chirpstack-watchdog.env",
        f"{bundle}/storage/macos/run-mac-watchdog.sh",
        "/Users/ihv/Library/Scripts/ihv/run-chirpstack-archive-watchdog.sh",
        f"{bundle}/storage/macos/com.ihv.chirpstack-archive-watchdog.plist",
        "--run-first",
    ]
    environment = environment_lines(install.stdin)
    assert environment["FAILURE_ALERT_AUDIT_TOKEN"] == TOKEN
    assert environment["IHV_ARCHIVE_HEARTBEAT_TOKEN"] == TOKEN
    assert environment["FAILURE_ALERT_AUDIT_URL"] == (
        "https://map-ihv-cenic.nrp-nautilus.io/alert-delivery-audit?event=alert_delivery"
    )
    assert environment["FAILURE_ALERT_AUDIT_REQUIRED"] == "1"
    assert environment["FAILURE_ALERT_NOTIFICATIONS_ENABLED"] == "0"
    assert environment["IHV_ARCHIVE_QOS_CUTOFF"] == "2026-10-20T00:00:00Z"
    assert environment["IHV_NIGHTLY_UPLOAD_RECONCILE_MAX_AGE_SECONDS"] == "900"
    assert environment["IHV_NEXTCLOUD_TEMP_AUDIT_INTERVAL_SECONDS"] == "21600"
    assert environment["IHV_NEXTCLOUD_TEMP_ORPHAN_AGE_SECONDS"] == "86400"
    assert environment["IHV_ARCHIVE_HEARTBEAT_URL"] == (
        "https://map-ihv-cenic.nrp-nautilus.io/chirpstack-integration/watchdog-heartbeat"
    )


def test_watchdog_deployer_defaults_to_the_watchdog_qos_cutoff(tmp_path: Path) -> None:
    """Without an override, the deployer writes the cutoff that the watchdog itself uses."""

    write_alert_secrets(
        tmp_path,
        "nrp-thingsboard/ihv-prometheus-email-smtp",
        "ihv-cenic/map-sensor-ingestion-runtime",
    )
    result, calls = run_deployer(WATCHDOG_DEPLOYER, tmp_path)

    assert result.returncode == 0, result.stderr
    environment = environment_lines(calls[-1].stdin)
    assert environment["IHV_ARCHIVE_QOS_CUTOFF"] == "2026-08-21T05:12:20Z"
    assert environment["IHV_ARCHIVE_QOS_CUTOFF"] == watchdog_contracts.DEFAULT_QOS_CUTOFF


def test_state_checks_have_one_direct_owner() -> None:
    """Keep state policy out of the host collector and deploy both focused owners."""

    for name in (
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
    deliveries = {
        sink: watchdog_delivery_checks.SinkDelivery(
            failing_rows=0, overdue_rows=0, successes=10, failures=0, last_error=None
        )
        for sink in SINKS
    }
    monkeypatch.setattr(
        watchdog_delivery_checks, "delivery_snapshot", lambda *_args: deliveries
    )
    monkeypatch.setattr(watchdog_nextcloud_audit, "_upload_bisync_is_running", lambda: True)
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
    config.media_hold_roots[0].mkdir()
    watchdog_nextcloud_audit.run_audit(config)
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
        "delivery-thingsboard",
        "delivery-influxdb",
        "delivery-postgres-http",
        "container-restarts",
        "disk-utilization",
        "nextcloud-temp-files",
        "media-sidecars",
        "media-trash",
        "media-holds",
        "nightly-upload",
        "media-landing",
        "nextcloud-push",
        "upload-bisync",
        "archive-parity",
        "archive-backup",
        "core-backup",
        "service-state-backup",
        "checksum-audit",
    ]
    assert [check.name for check in checks if not check.ok] == [
        "archive-backup",
        "core-backup",
        "service-state-backup",
        "checksum-audit",
    ]
    restarts = {check.name: check for check in checks}["container-restarts"]
    assert restarts.details["baseline"] is True
    observations = json.loads(config.observation_state_file.read_text(encoding="utf-8"))
    assert observations["version"] == 1
    assert observations["restart_counts"] == {service: 2 for service in services}
    assert observations["container_ids"] == {service: service for service in services}
    assert config.observation_state_file.stat().st_mode & 0o777 == 0o600
    assert config.observation_state_file.parent.stat().st_mode & 0o777 == 0o700
    steady = watchdog_checks.collect_checks(config, Runner())
    restarts = {check.name: check for check in steady}["container-restarts"]
    assert restarts.ok and restarts.details["baseline"] is False


def test_declared_deployment_bundle_imports_without_repository_sources(tmp_path: Path) -> None:
    """Import the shipped watchdog closure without a full checkout on the module path."""

    rsync = next(call for call in _deploy_watchdog(tmp_path) if call.tool == "rsync")
    assets = synced_paths(rsync)
    assert set(asset_inventory("failure_alert_asset_paths")) <= set(assets)
    for path in (
        "storage/scripts/mac_watchdog/watchdog_checks.py",
        "storage/scripts/mac_watchdog/watchdog_state_checks.py",
        "storage/scripts/mac_watchdog/watchdog_compose_checks.py",
        "storage/scripts/mac_watchdog/watchdog_contracts.py",
        "storage/scripts/mac_watchdog/nextcloud_temp_audit.py",
        "storage/scripts/mac_watchdog/watchdog_nextcloud_audit.py",
        "storage/scripts/mac_watchdog/log_rotation.py",
        "storage/macos/com.ihv.nextcloud-temp-audit.plist",
        "sensors/chirpstack/local_archive/compose_commands.py",
    ):
        assert path in assets
    bundle = tmp_path / "bundle"
    for relative_path in set(assets):
        destination = bundle / relative_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative_path, destination)
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            "import sys; sys.path.insert(0, sys.argv[1]); "
            "from storage.scripts.mac_watchdog import watchdog, watchdog_checks, "
            "watchdog_state_checks, watchdog_nextcloud_audit, log_rotation; "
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
