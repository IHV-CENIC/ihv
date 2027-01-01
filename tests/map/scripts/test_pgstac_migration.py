"""Keep migration maintenance independent of the changed SQL role."""

from __future__ import annotations

from pathlib import Path
import sys
from types import ModuleType

import pytest
import yaml

from map.scripts import pgstac_migrate
from tests.support.image_pin_support import OUR_REGISTRY, assert_pinned
from tests.support.k8s_manifest_support import (
    manifest_documents,
    manifest_resource,
    pod_spec_of,
)


ROOT = Path(__file__).resolve().parents[3]


def install_migration_double(
    monkeypatch: pytest.MonkeyPatch, *, blocked: bool = False
) -> list[str]:
    """Model the upstream migration's changed role and logged maintenance failure."""
    roles: list[str] = []

    class Database:
        def __init__(self, dsn: str = "") -> None:
            self.dsn = dsn
            self.role = "admin"
            self.version = "0.10.0"

        def __enter__(self) -> Database:
            return self

        def __exit__(self, *args: object) -> None:
            pass

        def run_queued(self) -> str:
            roles.append(self.role)
            if self.role != "admin" or blocked:
                raise RuntimeError("maintenance cannot run")
            return "complete"

        def queue_length(self) -> int:
            return int(blocked)

    class Migration:
        def __init__(self, database: Database) -> None:
            self.database = database

        def run_migration(self, target: str) -> str:
            self.database.role = "ingest"
            try:
                self.database.run_queued()
            except RuntimeError:
                # Upstream logs this error after the schema commit.
                pass
            return target

    db_module = ModuleType("pypgstac.db")
    db_module.PgstacDB = Database  # type: ignore[attr-defined]
    migrate_module = ModuleType("pypgstac.migrate")
    migrate_module.Migrate = Migration  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "pypgstac.db", db_module)
    monkeypatch.setitem(sys.modules, "pypgstac.migrate", migrate_module)
    monkeypatch.setattr(pgstac_migrate, "version", lambda _: "0.10.0")
    return roles


def test_queue_runs_as_administrator_after_migration_changes_role(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A changed migration role cannot leak into either queue-maintenance call."""
    roles = install_migration_double(monkeypatch)
    pgstac_migrate.main()
    assert roles == ["admin", "admin"]
    assert '"queueLength": 0' in capsys.readouterr().out


def test_logged_postcommit_queue_failure_cannot_report_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The final independent check surfaces maintenance errors logged by Migrate."""
    install_migration_double(monkeypatch, blocked=True)
    with pytest.raises(RuntimeError, match="maintenance cannot run"):
        pgstac_migrate.main()


def test_migration_rejects_unreviewed_package_version(monkeypatch: pytest.MonkeyPatch) -> None:
    """Reject a mismatched tool before database work begins."""
    roles = install_migration_double(monkeypatch)
    monkeypatch.setattr(pgstac_migrate, "version", lambda _: "0.9.12")
    with pytest.raises(RuntimeError, match="installed pypgstac package"):
        pgstac_migrate.main()
    assert roles == []


def test_native_and_compose_migrations_share_the_maintained_source() -> None:
    """Require image-owned source in Kubernetes and bounded execution in both recipes."""
    objects = manifest_documents(ROOT / "map/k8s/postgis-pgstac/postgis-pgstac.yaml")
    assert not any(
        item["kind"] == "ConfigMap" and item["metadata"]["name"] == "map-pgstac-migration"
        for item in objects
    )
    job = manifest_resource(objects, "Job")
    assert job["spec"]["backoffLimit"] == 0
    assert job["spec"]["activeDeadlineSeconds"] == 600
    pod = pod_spec_of(job)
    assert pod["restartPolicy"] == "Never"
    volumes = {volume["name"]: volume for volume in pod["volumes"]}
    assert "emptyDir" in volumes["migration"]
    assert volumes["db-ca"]["secret"]["secretName"] == "map-postgis-native-ca"
    (installer,) = pod["initContainers"]
    assert_pinned(installer["image"], OUR_REGISTRY + "ihv-operations")
    assert installer["command"] == [
        "cp",
        "/opt/ihv/pgstac/pgstac_migrate.py",
        "/migration/migrate.py",
    ]
    assert pod["containers"][0]["command"] == ["sh", "/scripts/pgstac-migrate.sh"]
    script = (ROOT / "map/k8s/postgis-pgstac/pgstac-migrate.sh").read_text()
    assert "timeout 300 python /migration/migrate.py" in script
    compose = yaml.safe_load((ROOT / "map/deployment/docker-compose.yml").read_text())
    migration = compose["services"]["pgstac-migrate"]
    assert "../scripts/pgstac_migrate.py:/migration/migrate.py:ro" in migration["volumes"]
    assert "timeout 300 python /migration/migrate.py" in migration["command"][-1]
