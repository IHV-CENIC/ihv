"""Guard the no-downtime ThingsBoard upgrade-backup orchestration."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from dashboard.thingsboard import backup_thingsboard_upgrade as backup_command
from dashboard.thingsboard import thingsboard_upgrade_backup_policy as backup_policy
from dashboard.thingsboard.thingsboard_upgrade_backup_policy import (
    UpgradeBackupRequest,
    select_ready_upgrade_pod,
    upgrade_backup_snapshot_resources,
    validate_upgrade_backup_request,
)


def _pod(name: str, *, phase: str = "Running", ready: bool = True) -> dict[str, object]:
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
    validated = validate_upgrade_backup_request(UpgradeBackupRequest(target_version=version))

    assert validated.target_version == version


@pytest.mark.parametrize("version", ["latest", "4.3;down", "4.3", "v4.3.1.3"])
def test_target_version_rejects_unpinned_or_shell_like_tags(version: str) -> None:
    with pytest.raises(ValueError, match="Invalid ThingsBoard target version"):
        validate_upgrade_backup_request(UpgradeBackupRequest(target_version=version))


def test_backup_root_is_confined_to_dedicated_mount() -> None:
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


def test_backup_policy_is_not_forwarded_by_the_command_module() -> None:
    """Keep request and live-selection policy exclusively on its direct owner."""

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
    for moved_name in (
        "UpgradeBackupRequest",
        "create_upgrade_backup",
        "select_ready_pod",
        "snapshot_resource_names",
        "validate_backup_root",
        "validate_target_version",
    ):
        assert moved_name not in backup_command.__dict__


def test_remote_helpers_never_stop_or_replace_the_live_compose_service() -> None:
    """Backup and drill helpers may only mutate disposable drill containers."""

    helper_dir = Path("dashboard/thingsboard")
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


def test_upgrade_readiness_evidence_requires_ui_gate_before_production() -> None:
    """A successful database drill must not imply production rollout approval."""

    evidence_path = Path(
        "dashboard/thingsboard/reconciliation/thingsboard-upgrade-readiness.json"
    )
    evidence = json.loads(evidence_path.read_text(encoding="utf-8"))

    assert evidence["production"]["production_mutated"] is False
    assert evidence["backup"]["archive_list_verified"] is True
    assert evidence["restore_and_migration_drill"]["full_restore_verified"] is True
    assert (
        evidence["restore_and_migration_drill"]["target_database_migration_verified"] is True
    )
    assert evidence["restore_and_migration_drill"]["tenant_widget_types_before"] == 2
    assert evidence["restore_and_migration_drill"]["tenant_widget_types_after"] == 2
    assert evidence["decision"]["production_upgrade_approved"] is False
    assert evidence["decision"]["remaining_gates"]
