"""Validate the ChirpStack local-archive database cutover, deploy, and rollout proofs."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, cast
from uuid import UUID

import pytest

from sensors.chirpstack.local_archive import (
    cutover as archive_cutover,
    install as archive_install,
    installation_runtime,
    schema as archive_schema,
)
from sensors.chirpstack.local_archive.cutover import (
    parse_cutoff,
    set_replay_enabled,
    validate_integration_rows,
)
from sensors.chirpstack.local_archive.installation_config import InstallationPaths
from tests.support.chirpstack_local_archive_support import REPO_ROOT
from tests.support.remote_mac_deploy_support import remote_argv, run_deployer, synced_paths


class _CutoverDeliveryRepository:
    """Record each delivery-ledger cutover step and check its exact arguments."""

    def __init__(self, calls: list[str]) -> None:
        self.calls = calls
        self.archive_dsn = "archive-dsn"

    def mark_verified_through(self, *, cutoff: datetime, expected_events: int) -> int:
        assert cutoff == datetime(2026, 8, 21, 5, 48, 57, tzinfo=timezone.utc)
        assert expected_events == 2
        self.calls.append("verify_delivery_boundary")
        return 6


class _CutoverIntegrationRepository:
    """Record each integration cutover step over one fixed inventory."""

    def __init__(self, calls: list[str]) -> None:
        self.calls = calls
        self.rows = [
            (f"application-{index}", kind, object(), object(), {})
            for kind in ("Http", "InfluxDb", "ThingsBoard")
            for index in range(2)
        ]

    def snapshot_integrations(self) -> int:
        self.calls.append("snapshot_integrations")
        return 2

    def read_direct_integrations(self, kinds: tuple[str, ...]) -> list[tuple[Any, ...]]:
        assert kinds == archive_cutover.DIRECT_KINDS
        self.calls.append("read_direct_integrations")
        return self.rows

    def backup_direct_integrations(
        self,
        *,
        cutover_id: UUID,
        rows: list[tuple[Any, ...]],
    ) -> int:
        assert isinstance(cutover_id, UUID)
        assert rows == self.rows
        self.calls.append("backup_direct_integrations")
        return len(rows)

    def delete_direct_integrations(
        self,
        kinds: tuple[str, ...],
        *,
        expected_rows: int,
    ) -> int:
        assert kinds == archive_cutover.DIRECT_KINDS
        assert expected_rows == len(self.rows)
        self.calls.append("delete_direct_integrations")
        return expected_rows

    def restore_direct_integrations(self, *, cutover_id: UUID) -> int:
        assert isinstance(cutover_id, UUID)
        self.calls.append("restore_direct_integrations")
        return len(self.rows)


def test_database_cutover_uses_separate_ledger_and_integration_owners(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Run the cutover steps in order across the delivery ledger and the integration owner."""

    calls: list[str] = []
    repository = _CutoverDeliveryRepository(calls)
    integrations = _CutoverIntegrationRepository(calls)
    cutoff = datetime(2026, 8, 21, 5, 48, 57, tzinfo=timezone.utc)
    monkeypatch.setattr(
        archive_schema,
        "initialize_archive_database",
        lambda dsn: calls.append("initialize_archive") if dsn == "archive-dsn" else None,
    )

    report = archive_cutover.apply_database_cutover(
        cast(Any, repository),
        cast(Any, integrations),
        cutoff=cutoff,
        expected_events=2,
        expected_per_kind=2,
    )

    assert calls == [
        "initialize_archive",
        "snapshot_integrations",
        "read_direct_integrations",
        "backup_direct_integrations",
        "verify_delivery_boundary",
        "delete_direct_integrations",
    ]
    assert report["verified_deliveries"] == 6
    assert report["configuration_snapshots_refreshed"] == 2
    assert report["direct_integrations_backed_up"] == 6
    assert report["direct_integrations_removed"] == 6
    assert report["credentials_in_report"] is False

    cutover_id = UUID(str(report["cutover_id"]))
    rollback = archive_cutover.rollback_database_cutover(
        cast(Any, integrations),
        cutover_id=cutover_id,
    )
    assert calls[-1] == "restore_direct_integrations"
    assert rollback["direct_integrations_restored"] == 6


def test_cutover_requires_complete_integrations_and_owner_only_replay_switch(
    tmp_path: Path,
) -> None:
    """Refuse a changed integration inventory, and keep the replay switch file private."""

    rows = [
        (f"application-{index}", kind, object(), object(), {})
        for kind in ("Http", "InfluxDb", "ThingsBoard")
        for index in range(2)
    ]
    assert validate_integration_rows(rows, expected_per_kind=2) == rows
    with pytest.raises(ValueError, match="inventory changed"):
        validate_integration_rows(rows[:-1], expected_per_kind=2)

    environment = tmp_path / ".env.local-archive"
    environment.write_text("ARCHIVE_REPLAY_ENABLED=false\nOTHER=value\n")
    environment.chmod(0o600)
    set_replay_enabled(environment, enabled=True)
    assert environment.read_text() == "ARCHIVE_REPLAY_ENABLED=true\nOTHER=value\n"
    assert environment.stat().st_mode & 0o077 == 0
    assert parse_cutoff("2026-08-21T05:48:57Z").tzinfo is not None
    with pytest.raises(ValueError, match="timezone"):
        parse_cutoff("2026-08-21T05:48:57")


@pytest.mark.parametrize(
    ("replay", "replay_option"), [("false", ""), ("true", "--enable-replay")]
)
def test_deployer_uses_last_working_vpn_alias_and_explicit_runtime_path(
    tmp_path: Path, replay: str, replay_option: str
) -> None:
    """Deploy over the known SSH alias with an explicit remote path and staged assets."""

    result, calls = run_deployer(
        "sensors/chirpstack/deploy_local_archive.sh",
        tmp_path,
        "tmp/rollout-under-test.json",
        environment={
            "IHV_ARCHIVE_REPLAY_ENABLED": replay,
            "IHV_CHIRPSTACK_SSH_BIND_ADDRESS": "192.0.2.6",
        },
    )

    assert result.returncode == 0, result.stderr
    assert [call.tool for call in calls] == ["ssh", "rsync", "ssh", "scp"]
    _, rsync, install, fetch = calls
    assert install.argv[-2] == "ihv@ihv-mac-studio"
    assert "BindAddress=192.0.2.6" in install.argv
    assert "BindAddress=192.0.2.6" in fetch.argv
    assert synced_paths(rsync)[:8] == [
        "sensors/transport/http_transport.py",
        "sensors/chirpstack/__init__.py",
        "sensors/chirpstack/dragino_history_codec.py",
        "sensors/chirpstack/sensor_telemetry_safety.py",
        "sensors/chirpstack/local_archive",
        "sensors/influxdb/line_protocol.py",
        "common/io/private_files.py",
        "common/values/numeric_values.py",
    ]
    assert "k8s/alerting/send_failure_alert.py" in synced_paths(rsync)
    remote_path, bundle, remote_report, option = remote_argv(install)[4:]
    assert remote_path.startswith("/opt/homebrew/bin:/usr/local/bin:")
    assert bundle == "/Users/ihv/chirpstack-docker/local-archive/repo"
    assert remote_report == "/Users/ihv/chirpstack-docker/local-archive/rollout.json"
    assert option == replay_option
    assert fetch.argv[-2:] == [
        f"ihv@ihv-mac-studio:{remote_report}",
        f"{REPO_ROOT}/tmp/rollout-under-test.json",
    ]


def test_deployer_rejects_an_unknown_replay_setting(tmp_path: Path) -> None:
    """Stop with exit 2 before any remote change when replay is neither true nor false."""

    result, calls = run_deployer(
        "sensors/chirpstack/deploy_local_archive.sh",
        tmp_path,
        environment={"IHV_ARCHIVE_REPLAY_ENABLED": "yes"},
    )

    assert result.returncode == 2
    assert "IHV_ARCHIVE_REPLAY_ENABLED must be true or false" in result.stderr
    assert calls == []


def test_installer_orders_runtime_cutover_around_a_receipt_baseline(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Take a receipt baseline before the cutover and wait for new receipts after it."""

    paths = InstallationPaths(
        compose_dir=tmp_path / "compose",
        repo_root=tmp_path / "repo",
        backup_root=tmp_path / "backups",
    )
    source_files = (
        paths.base_compose,
        paths.chirpstack_config,
        paths.gateway_bridge_config,
        paths.gateway_bridge_basicstation_config,
        paths.mosquitto_config,
        paths.archive_broker_config,
        paths.overlay_source,
    )
    for path in source_files:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"source={path.name}\n")
    paths.overlay.write_text("prior overlay\n")

    calls: list[tuple[str, ...]] = []
    expected_baseline = {
        "application_receipts": 4,
        "gateway_frames": 5,
        "application_qos0": 0,
        "gateway_qos0": 0,
    }
    summary = {
        **expected_baseline,
        "application_receipts": 5,
        "gateway_frames": 6,
        "configuration_snapshots": 2,
    }

    def run_postgres_sql(
        actual_paths: InstallationPaths,
        database: str,
        sql: str,
    ) -> None:
        assert actual_paths is paths
        assert "chirpstack_integration" in sql
        calls.append(("postgres", database))

    def run_compose(
        actual_paths: InstallationPaths,
        *arguments: str,
        **options: object,
    ) -> None:
        assert actual_paths is paths
        calls.append(("compose", *arguments, repr(options)))

    def verify_qos(
        actual_paths: InstallationPaths,
        *,
        service: str,
        config_path: str,
        client_id: str,
    ) -> None:
        assert actual_paths is paths
        assert config_path.endswith(".toml")
        calls.append(("qos", service, client_id))

    def wait_for_live_receipts(
        actual_paths: InstallationPaths,
        *,
        baseline: dict[str, int],
        timeout_seconds: int,
    ) -> dict[str, int]:
        assert actual_paths is paths
        assert baseline == expected_baseline
        calls.append(("live-receipts", str(timeout_seconds)))
        return summary

    monkeypatch.setattr(archive_install.secrets, "token_hex", lambda _length: "abc123")
    monkeypatch.setattr(
        archive_install,
        "patch_chirpstack_config",
        lambda text: text + "patched chirpstack\n",
    )
    monkeypatch.setattr(
        archive_install,
        "patch_gateway_bridge_config",
        lambda text, *, client_id: text + f"patched {client_id}\n",
    )
    monkeypatch.setattr(
        archive_install,
        "patch_mosquitto_config",
        lambda text: text + "patched mosquitto\n",
    )
    monkeypatch.setattr(installation_runtime, "run_postgres_sql", run_postgres_sql)
    monkeypatch.setattr(installation_runtime, "run_compose", run_compose)
    monkeypatch.setattr(installation_runtime, "verify_gateway_qos_config", verify_qos)
    monkeypatch.setattr(
        installation_runtime,
        "wait_for_mqtt_subscription",
        lambda actual_paths, *, timeout_seconds: calls.append(
            ("subscription", str(timeout_seconds))
        ),
    )
    monkeypatch.setattr(
        installation_runtime,
        "wait_for_mqtt_bridge",
        lambda actual_paths, *, timeout_seconds: calls.append(
            ("bridge", str(timeout_seconds))
        ),
    )

    def read_status(actual_paths: InstallationPaths) -> dict[str, int]:
        assert actual_paths is paths
        calls.append(("baseline",))
        return expected_baseline

    monkeypatch.setattr(installation_runtime, "read_archive_status", read_status)
    monkeypatch.setattr(
        installation_runtime,
        "wait_for_live_receipts",
        wait_for_live_receipts,
    )

    report = archive_install.install(paths)

    assert calls == [
        ("postgres", "postgres"),
        ("postgres", "chirpstack"),
        ("compose", "config", "{'capture_output': True}"),
        ("qos", "chirpstack-gateway-bridge", "ihv-gateway-udp"),
        (
            "qos",
            "chirpstack-gateway-bridge-basicstation",
            "ihv-gateway-basic",
        ),
        (
            "compose",
            "build",
            "chirpstack-local-archive",
            "mosquitto-archive",
            "{}",
        ),
        (
            "compose",
            "stop",
            "chirpstack",
            "chirpstack-gateway-bridge",
            "chirpstack-gateway-bridge-basicstation",
            "{}",
        ),
        (
            "compose",
            "up",
            "-d",
            "--force-recreate",
            "mosquitto-archive",
            "{}",
        ),
        (
            "compose",
            "up",
            "-d",
            "chirpstack-local-archive",
            "chirpstack-local-replay",
            "{}",
        ),
        ("subscription", "30"),
        ("compose", "up", "-d", "--force-recreate", "mosquitto", "{}"),
        ("bridge", "30"),
        ("baseline",),
        (
            "compose",
            "up",
            "-d",
            "--force-recreate",
            "chirpstack",
            "chirpstack-gateway-bridge",
            "chirpstack-gateway-bridge-basicstation",
            "{}",
        ),
        ("live-receipts", "60"),
    ]
    assert report["summary"] == summary
    assert report["replay_enabled"] is False
    assert report["credentials_in_report"] is False
    assert paths.environment.stat().st_mode & 0o077 == 0
    assert paths.overlay.read_text() == paths.overlay_source.read_text()
    assert Path(report["backup"]).joinpath(paths.overlay.name).read_text() == "prior overlay\n"


def test_live_rollout_report_retains_durability_and_verified_cutover_proof() -> None:
    """Retain credential-free proof that the rollout kept QoS 1 across both restarts."""

    report = json.loads(
        (
            REPO_ROOT
            / (
                "tests/fixtures/operational_evidence/sensors/chirpstack/evidence/"
                "local-archive-rollout.json"
            )
        ).read_text()
    )

    assert report["credentials_in_report"] is False
    assert report["replay_enabled"] is True
    assert report["external_sink_requests_during_install"] == 0
    assert report["broker_archive_bridge_qos"] == 1
    verification = report["post_deploy_verification"]
    assert verification["delivery_attempts"] == 0
    assert verification["broker_startup_warnings"] == 0
    for proof_name in ("archive_subscriber_restart", "archive_broker_restart"):
        proof = verification[proof_name]
        assert proof["gateway_frames_after"] > proof["gateway_frames_before"]
        assert proof["newest_qos"] == 1
    cutover = report["delivery_cutover"]
    assert cutover["verified_events"] == 335
    assert cutover["verified_deliveries"] == 1005
    assert cutover["direct_integrations_backed_up"] == 33
    assert cutover["direct_integrations_remaining"] == 0


def test_live_sink_parity_report_proves_frozen_and_post_cutover_delivery() -> None:
    """Retain credential-free proof that every sink matched before and after the cutover."""

    report = json.loads(
        (
            REPO_ROOT
            / (
                "tests/fixtures/operational_evidence/sensors/chirpstack/evidence/"
                "local-archive-sink-parity.json"
            )
        ).read_text()
    )

    assert report["credentials_in_report"] is False
    assert report["frozen_audit"]["local_archive_events"] == 335
    for sink in ("thingsboard", "influx_primary", "influx_standby"):
        assert report["frozen_audit"][sink]["missing_packet_identities"] == 0
        assert report["frozen_audit"][sink]["decoded_payload_conflicts"] == 0
    assert report["frozen_audit"]["postgres_http"]["missing_packet_identities"] == 0
    assert report["post_cutover_live_proof"]["f_port"] == 3
    assert report["post_cutover_live_proof"]["external_postgres_exact_match"] is True
    fleet = report["post_cutover_fleet_proof"]
    assert fleet["active_devices"] == 25
    assert fleet["archive_events"] * 3 == fleet["delivery_rows"]
    assert fleet["non_delivered_rows"] == 0
    assert set(fleet["last_device_to_report"]["sink_http_status"]) == {
        "influxdb",
        "postgres_http",
        "thingsboard",
    }
