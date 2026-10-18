"""Guard the no-downtime ThingsBoard upgrade-backup orchestration."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sensors.thingsboard import backup_thingsboard_upgrade as backup_command
from sensors.thingsboard import (
    thingsboard_upgrade_backup_kubernetes as backup_kubernetes,
)
from sensors.thingsboard import thingsboard_upgrade_backup_policy as backup_policy
from sensors.thingsboard.thingsboard_upgrade_backup_policy import (
    UpgradeBackupRequest,
    select_ready_upgrade_pod,
    upgrade_backup_snapshot_resources,
    validate_upgrade_backup_request,
)


def _pod(name: str, *, phase: str = "Running", ready: bool = True) -> dict[str, object]:
    """Build one Pod status with a settable phase and container readiness."""

    return {
        "metadata": {"name": name},
        "status": {
            "phase": phase,
            "containerStatuses": [{"ready": ready}, {"ready": ready}],
        },
    }


def _deployment(*volumes: dict[str, object]) -> dict[str, object]:
    return {
        "metadata": {"name": "thingsboard-dind-auto"},
        "spec": {"template": {"spec": {"volumes": list(volumes)}}},
    }


def test_select_ready_pod_requires_one_fully_ready_runtime() -> None:
    """Never choose an ambiguous, pending, or partially ready live target."""

    pod_name = select_ready_upgrade_pod({"items": [_pod("tb-live")]})

    assert pod_name == "tb-live"
    with pytest.raises(ValueError, match="exactly one"):
        select_ready_upgrade_pod({"items": [_pod("tb-a"), _pod("tb-b")]})
    with pytest.raises(ValueError, match="exactly one"):
        select_ready_upgrade_pod({"items": [_pod("tb-live", ready=False)]})


def test_snapshot_resources_include_every_mounted_claim_once() -> None:
    """The reconstruction snapshot follows PVC references from the live deployment."""

    deployment = _deployment(
        {"name": "data", "persistentVolumeClaim": {"claimName": "tb-data"}},
        {"name": "again", "persistentVolumeClaim": {"claimName": "tb-data"}},
        {"name": "config", "configMap": {"name": "tb-config"}},
    )

    resources = upgrade_backup_snapshot_resources(deployment)

    assert resources[0] == "deployment/thingsboard-dind-auto"
    assert resources.count("pvc/tb-data") == 1
    assert "configmap/thingsboard-dind-compose" in resources
    assert "service/thingsboard-dind-lb" in resources


@pytest.mark.parametrize("version", ["4.3.1", "4.3.1.3"])
def test_target_version_accepts_numeric_release_tags(version: str) -> None:
    """Accept a pinned numeric ThingsBoard release tag."""

    validated = validate_upgrade_backup_request(UpgradeBackupRequest(target_version=version))

    assert validated.target_version == version


@pytest.mark.parametrize("version", ["latest", "4.3;down", "4.3", "v4.3.1.3"])
def test_target_version_rejects_unpinned_or_shell_like_tags(version: str) -> None:
    """Reject an unpinned tag or one that carries shell characters."""

    with pytest.raises(ValueError, match="Invalid ThingsBoard target version"):
        validate_upgrade_backup_request(UpgradeBackupRequest(target_version=version))


def test_backup_root_is_confined_to_dedicated_mount() -> None:
    """Confine the backup root to its dedicated mount, and reject any escape."""

    validated = validate_upgrade_backup_request(
        UpgradeBackupRequest(backup_root="/backup/docker/thingsboard-upgrade/operator-a/")
    )
    assert validated.backup_root == "/backup/docker/thingsboard-upgrade/operator-a"
    for unsafe in (
        "/backup/postgres",
        "/backup/docker/thingsboard-upgrade;touch-x",
        "/backup/docker/thingsboard-upgrade/../escape",
    ):
        with pytest.raises(ValueError, match="Invalid ThingsBoard backup root"):
            validate_upgrade_backup_request(UpgradeBackupRequest(backup_root=unsafe))


def test_existing_backup_requires_a_drill_below_the_configured_root() -> None:
    """Validate cross-field reuse guards before the command reads cluster state."""

    existing_backup = "/backup/docker/thingsboard-upgrade/verified-bundle/"
    with pytest.raises(ValueError, match="requires --upgrade-drill"):
        validate_upgrade_backup_request(UpgradeBackupRequest(existing_backup=existing_backup))
    with pytest.raises(ValueError, match="below the configured backup root"):
        validate_upgrade_backup_request(
            UpgradeBackupRequest(
                backup_root="/backup/docker/thingsboard-upgrade/operator-a",
                existing_backup=existing_backup,
                upgrade_drill=True,
            )
        )

    validated = validate_upgrade_backup_request(
        UpgradeBackupRequest(existing_backup=existing_backup, upgrade_drill=True)
    )

    assert validated.existing_backup == existing_backup.rstrip("/")


def test_policy_and_kubernetes_transport_are_direct_owners() -> None:
    """Keep policy and live transport exclusively on their direct owners."""

    assert set(backup_policy.__all__) == {
        "DEFAULT_BACKUP_ROOT",
        "DEFAULT_DEPLOYMENT",
        "DEFAULT_MANAGER_CONTAINER",
        "DEFAULT_NAMESPACE",
        "DEFAULT_TARGET_VERSION",
        "UpgradeBackupRequest",
        "select_ready_upgrade_pod",
        "upgrade_backup_snapshot_resources",
        "validate_upgrade_backup_request",
    }
    assert backup_kubernetes.__all__ == [
        "kubectl_json",
        "run_remote_helper",
        "snapshot_kubernetes_resources",
    ]
    for moved_name in (
        "UpgradeBackupRequest",
        "create_upgrade_backup",
        "kubectl_json",
        "run_remote_helper",
        "select_ready_pod",
        "snapshot_kubernetes_resources",
        "snapshot_resource_names",
        "validate_backup_root",
        "validate_target_version",
    ):
        assert moved_name not in backup_command.__dict__

    repository = Path(__file__).resolve().parents[1]
    command_source = (
        repository / "sensors/thingsboard/backup_thingsboard_upgrade.py"
    ).read_text(encoding="utf-8")
    transport_source = (
        repository / "sensors/thingsboard/thingsboard_upgrade_backup_kubernetes.py"
    ).read_text(encoding="utf-8")
    assert "thingsboard_upgrade_backup_kubernetes as _kubernetes" in command_source
    assert "subprocess" not in command_source
    assert "def _run_checked(" not in command_source
    assert "def kubectl_json(" not in command_source
    assert "def run_remote_helper(" not in command_source
    assert "def snapshot_kubernetes_resources(" not in command_source
    assert "import subprocess" in transport_source
    assert "argparse" not in transport_source
    assert "datetime" not in transport_source
    assert "print(" not in transport_source


def test_kubectl_json_owns_scoped_object_decoding(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep namespace flags, output mode, and object-shape checks in the transport."""

    calls: list[tuple[tuple[str, ...], bytes | None]] = []

    def fake_run_checked(args: tuple[str, ...], *, input_bytes: bytes | None = None) -> bytes:
        calls.append((args, input_bytes))
        return b'{"items": []}'

    monkeypatch.setattr(backup_kubernetes, "_run_checked", fake_run_checked)

    assert backup_kubernetes.kubectl_json("vineyard", "get", "pods") == {"items": []}
    assert calls == [(("kubectl", "-n", "vineyard", "get", "pods", "-o", "json"), None)]

    monkeypatch.setattr(backup_kubernetes, "_run_checked", lambda _args: b"[]")
    with pytest.raises(ValueError, match="object-shaped"):
        backup_kubernetes.kubectl_json("vineyard", "get", "pods")


def test_remote_helper_streams_exact_script_to_selected_manager(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Preserve the checked stdin and argument boundary of remote helper execution."""

    helper = tmp_path / "helper.sh"
    helper.write_bytes(b"set -eu\nprintf 'verified\\n'\n")
    request = UpgradeBackupRequest(namespace="vineyard", manager_container="manager")
    calls: list[tuple[tuple[str, ...], bytes | None]] = []

    def fake_run_checked(args: tuple[str, ...], *, input_bytes: bytes | None = None) -> bytes:
        calls.append((args, input_bytes))
        return b"verified\n"

    monkeypatch.setattr(backup_kubernetes, "_run_checked", fake_run_checked)

    assert (
        backup_kubernetes.run_remote_helper(
            request,
            "thingsboard-0",
            helper,
            "--finalize",
            "/backup/bundle",
        )
        == "verified\n"
    )
    assert calls == [
        (
            (
                "kubectl",
                "-n",
                "vineyard",
                "exec",
                "-i",
                "thingsboard-0",
                "-c",
                "manager",
                "--",
                "sh",
                "-s",
                "--",
                "--finalize",
                "/backup/bundle",
            ),
            helper.read_bytes(),
        )
    ]


def test_resource_snapshot_pipes_yaml_to_private_remote_file(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Preserve reconstruction capture and the remote mode-077 write contract."""

    request = UpgradeBackupRequest(namespace="vineyard", manager_container="manager")
    calls: list[tuple[tuple[str, ...], bytes | None]] = []

    def fake_run_checked(args: tuple[str, ...], *, input_bytes: bytes | None = None) -> bytes:
        calls.append((args, input_bytes))
        return b"kind: List\n" if len(calls) == 1 else b""

    monkeypatch.setattr(backup_kubernetes, "_run_checked", fake_run_checked)

    backup_kubernetes.snapshot_kubernetes_resources(
        request,
        "thingsboard-0",
        ("deployment/thingsboard", "pvc/thingsboard-data"),
        "/backup/bundle",
    )

    assert calls[0] == (
        (
            "kubectl",
            "-n",
            "vineyard",
            "get",
            "deployment/thingsboard",
            "pvc/thingsboard-data",
            "-o",
            "yaml",
        ),
        None,
    )
    assert calls[1][0] == (
        "kubectl",
        "-n",
        "vineyard",
        "exec",
        "-i",
        "thingsboard-0",
        "-c",
        "manager",
        "--",
        "sh",
        "-c",
        'umask 077; cat > "$1/kubernetes.yaml"',
        "--",
        "/backup/bundle",
    )
    assert calls[1][1] == b"kind: List\n"


def test_remote_helpers_never_stop_or_replace_the_live_compose_service() -> None:
    """Backup and drill helpers may only mutate disposable drill containers."""

    helper_dir = Path("sensors/thingsboard")
    backup = (helper_dir / "thingsboard_upgrade_backup_remote.sh").read_text()
    drill = (helper_dir / "thingsboard_upgrade_drill_remote.sh").read_text()
    combined = f"{backup}\n{drill}"

    assert "docker compose stop" not in combined
    assert "docker compose down" not in combined
    assert "docker compose up" not in combined
    assert "pg_dump " in backup
    assert "pg_restore " in drill
    assert "--network create" not in drill
    assert "docker network create --internal" in drill
    assert "UPGRADE_TB=true" in drill
    assert "psql -X -U postgres -d thingsboard_restore" in drill
    assert "tenant_widget_type_count" in backup
    assert "system_widget_catalog_migration_expected=true" in drill


def test_upgrade_readiness_evidence_requires_cutover_gates_before_production() -> None:
    """Successful native staging must not imply production cutover approval."""

    evidence_path = Path(
        "tests/fixtures/operational_evidence/sensors/thingsboard/evidence/thingsboard-upgrade-readiness.json"
    )
    evidence = json.loads(evidence_path.read_text(encoding="utf-8"))

    assert evidence["production"]["production_mutated"] is False
    assert evidence["backup"]["archive_list_verified"] is True
    assert evidence["backup"]["isolated_restore_verified"] is True
    assert evidence["backup"]["isolated_migration_verified"] is True
    staging = evidence["native_staging"]
    assert staging["tenant_widget_types_before"] == 2
    assert staging["tenant_widget_types_after"] == 2
    assert staging["application"]["browser_dashboard_rows_loaded"] == 15
    assert staging["application"]["browser_console_errors"] == 0
    assert staging["application"]["transport_probe"]["http_and_mqtt_values_persisted"]
    monitoring = evidence["monitoring"]
    assert monitoring["active_influxdb_targets"] == 2
    assert monitoring["healthy_alert_rules"] == 11
    assert monitoring["current_firing_alerts"] == 0
    assert monitoring["memory_warning_ratio"] == 0.7
    assert monitoring["memory_critical_ratio"] == 0.85
    assert monitoring["detects_oom_eviction_restart"] is True
    assert monitoring["detects_influx_query_5xx_and_compaction_backlog"] is True
    assert monitoring["smtp_email_bridge"] == "ihv-prometheus-alert-email"
    assert monitoring["smtp_email_bridge_schedule"] == "* * * * *"
    assert monitoring["smtp_email_bridge_guaranteed_qos"] is True
    assert monitoring["smtp_email_bridge_last_run_succeeded"] is True
    assert monitoring["smtp_failure_and_recovery_delivery_validated"] is True
    transport = evidence["public_transport_contract"]
    assert transport["resolved"] is True
    assert transport["production_routing_mutated"] is False
    assert transport["recheck_before_cutover"] is True
    assert evidence["decision"]["production_upgrade_approved"] is False
    assert evidence["decision"]["remaining_gates"] == [
        "Name the maintenance window and rollback operator",
        "Quiesce writers and create a final verified bundle immediately before cutover",
    ]
