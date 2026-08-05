"""Guard the no-downtime ThingsBoard upgrade-backup orchestration."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from dashboard.thingsboard.backup_thingsboard_upgrade import (
    select_ready_pod,
    snapshot_resource_names,
    validate_backup_root,
    validate_target_version,
)


def _pod(name: str, *, phase: str = "Running", ready: bool = True) -> dict[str, object]:
    return {
        "metadata": {"name": name},
        "status": {
            "phase": phase,
            "containerStatuses": [{"ready": ready}, {"ready": ready}],
        },
    }


def test_select_ready_pod_requires_one_fully_ready_runtime() -> None:
    """Never choose an ambiguous, pending, or partially ready live target."""

    assert select_ready_pod({"items": [_pod("tb-live")]}) == "tb-live"
    with pytest.raises(ValueError, match="exactly one"):
        select_ready_pod({"items": [_pod("tb-a"), _pod("tb-b")]})
    with pytest.raises(ValueError, match="exactly one"):
        select_ready_pod({"items": [_pod("tb-live", ready=False)]})


def test_snapshot_resources_include_every_mounted_claim_once() -> None:
    """The reconstruction snapshot follows PVC references from the live deployment."""

    deployment = {
        "metadata": {"name": "thingsboard-dind-auto"},
        "spec": {
            "template": {
                "spec": {
                    "volumes": [
                        {"name": "data", "persistentVolumeClaim": {"claimName": "tb-data"}},
                        {"name": "again", "persistentVolumeClaim": {"claimName": "tb-data"}},
                        {"name": "config", "configMap": {"name": "tb-config"}},
                    ]
                }
            }
        },
    }

    resources = snapshot_resource_names(deployment)

    assert resources[0] == "deployment/thingsboard-dind-auto"
    assert resources.count("pvc/tb-data") == 1
    assert "configmap/thingsboard-dind-compose" in resources
    assert "service/thingsboard-dind-lb" in resources


@pytest.mark.parametrize("version", ["4.3.1", "4.3.1.3"])
def test_target_version_accepts_numeric_release_tags(version: str) -> None:
    assert validate_target_version(version) == version


@pytest.mark.parametrize("version", ["latest", "4.3;down", "4.3", "v4.3.1.3"])
def test_target_version_rejects_unpinned_or_shell_like_tags(version: str) -> None:
    with pytest.raises(ValueError, match="Invalid ThingsBoard target version"):
        validate_target_version(version)


def test_backup_root_is_confined_to_dedicated_mount() -> None:
    assert (
        validate_backup_root("/backup/docker/thingsboard-upgrade/operator-a/")
        == "/backup/docker/thingsboard-upgrade/operator-a"
    )
    for unsafe in (
        "/backup/postgres",
        "/backup/docker/thingsboard-upgrade;touch-x",
        "/backup/docker/thingsboard-upgrade/../escape",
    ):
        with pytest.raises(ValueError, match="Invalid ThingsBoard backup root"):
            validate_backup_root(unsafe)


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
