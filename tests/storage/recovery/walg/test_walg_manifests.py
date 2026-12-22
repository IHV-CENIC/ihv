"""Contracts of the WAL-G archiver manifests for CVAT PostgreSQL West and TimescaleDB West."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[4]
MANIFESTS = {
    "cvat-postgres-walg": ROOT / "vision/cvat/k8s/cvat-postgres-walg.yaml",
    "thingsboard-timescaledb-walg": ROOT / "sensors/influxdb/runtime/timescaledb-walg.yaml",
}
SLOT_PATCH = ROOT / "sensors/influxdb/runtime/timescaledb-replication-source.patch.yaml"
IMAGE_PREFIX = "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-wal-g@sha256:"
# Settings that pick the database, the slot, and the archive. All three workloads share them.
SHARED_PREFIXES = ("PG", "WALG_SLOTNAME", "WALG_COMPRESSION_METHOD", "WALG_S3_PREFIX", "AWS_")


def _workloads(name: str) -> dict[str, dict[str, Any]]:
    documents = list(yaml.safe_load_all(MANIFESTS[name].read_text(encoding="utf-8")))
    return {document["metadata"]["name"]: document for document in documents}


def _pod(workload: dict[str, Any]) -> dict[str, Any]:
    if workload["kind"] == "CronJob":
        return workload["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    return workload["spec"]["template"]["spec"]


def _container(workload: dict[str, Any]) -> dict[str, Any]:
    (container,) = _pod(workload)["containers"]
    return container


def _env(workload: dict[str, Any]) -> dict[str, Any]:
    return {item["name"]: item for item in _container(workload)["env"]}


def _shared(workload: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value for key, value in _env(workload).items() if key.startswith(SHARED_PREFIXES)
    }


@pytest.mark.parametrize("name", sorted(MANIFESTS))
def test_each_archive_has_a_receiver_a_backup_and_a_check(name: str) -> None:
    """Declare one receiver Deployment and the backup and check CronJobs, in that order."""
    workloads = _workloads(name)

    assert [(w["kind"], key) for key, w in workloads.items()] == [
        ("Deployment", f"{name}-receiver"),
        ("CronJob", f"{name}-backup"),
        ("CronJob", f"{name}-check"),
    ]
    receiver, backup, check = workloads.values()
    assert _container(receiver)["command"] == ["wal-g", "wal-receive"]
    assert _container(backup)["command"] == ["wal-g", "backup-push"]
    assert _container(check)["command"] == [
        "python3",
        "-m",
        "storage.recovery.walg.walg_archive_check",
    ]


@pytest.mark.parametrize("name", sorted(MANIFESTS))
def test_all_three_workloads_use_one_image_database_slot_and_archive(name: str) -> None:
    """Share the pinned image, connection, slot, archive, mounts, and volumes."""
    receiver, backup, check = _workloads(name).values()

    images = {_container(w)["image"] for w in (receiver, backup, check)}
    assert len(images) == 1
    (image,) = images
    assert image.startswith(IMAGE_PREFIX)
    assert len(image.removeprefix(IMAGE_PREFIX)) == 64
    assert _shared(receiver) == _shared(backup) == _shared(check)
    assert _container(receiver)["volumeMounts"] == _container(check)["volumeMounts"]
    assert _container(backup)["volumeMounts"] == _container(check)["volumeMounts"]
    assert _pod(receiver)["volumes"] == _pod(backup)["volumes"] == _pod(check)["volumes"]


@pytest.mark.parametrize("name", sorted(MANIFESTS))
def test_the_archive_verifies_the_server_and_has_its_own_prefix(name: str) -> None:
    """Verify the server certificate, and keep each archive under its own WAL-G prefix."""
    env = _env(_workloads(name)[f"{name}-receiver"])
    prefixes = {
        _env(_workloads(other)[f"{other}-receiver"])["WALG_S3_PREFIX"]["value"]
        for other in MANIFESTS
    }

    assert env["PGSSLMODE"]["value"] == "verify-full"
    assert env["WALG_SLOTNAME"]["value"] == "ihv_walg_archive"
    assert env["WALG_S3_PREFIX"]["value"].startswith("s3://ihv-cenic/IHV/BACKUPS/walg/")
    assert len(prefixes) == len(MANIFESTS)


@pytest.mark.parametrize("name", sorted(MANIFESTS))
def test_one_receiver_holds_the_slot_and_a_stale_one_restarts(name: str) -> None:
    """Run one receiver with Recreate, and restart it when the primary's slot is not active."""
    receiver = _workloads(name)[f"{name}-receiver"]
    probe = _container(receiver)["livenessProbe"]

    assert receiver["spec"]["replicas"] == 1
    assert receiver["spec"]["strategy"] == {"type": "Recreate"}
    script = probe["exec"]["command"][-1]
    assert "pg_replication_slots" in script
    assert "$WALG_SLOTNAME" in script
    assert probe["periodSeconds"] * probe["failureThreshold"] <= 120


@pytest.mark.parametrize("name", sorted(MANIFESTS))
def test_the_check_allows_one_backup_period_and_two_hours(name: str) -> None:
    """Fail the check when the newest backup is one schedule period plus two hours old."""
    workloads = _workloads(name)
    schedule = workloads[f"{name}-backup"]["spec"]["schedule"].split()
    hours = float(_env(workloads[f"{name}-check"])["WALG_CHECK_MAX_BACKUP_AGE_HOURS"]["value"])

    period = 168 if schedule[4] != "*" else 24
    assert schedule[2:4] == ["*", "*"]
    assert hours == period + 2


@pytest.mark.parametrize("name", sorted(MANIFESTS))
def test_an_evicted_pod_does_not_fail_a_backup_or_check(name: str) -> None:
    """Ignore a Pod that node remediation evicts, and fail on any other Pod failure."""
    for kind in ("backup", "check"):
        job = _workloads(name)[f"{name}-{kind}"]["spec"]["jobTemplate"]["spec"]

        assert job["backoffLimit"] == 0
        assert job["podFailurePolicy"]["rules"] == [
            {
                "action": "Ignore",
                "onPodConditions": [{"type": "DisruptionTarget", "status": "True"}],
            }
        ]


def test_patroni_keeps_the_timescaledb_archive_slot() -> None:
    """Declare the receiver's slot as a permanent Patroni slot, which Patroni does not drop."""
    receiver = _workloads("thingsboard-timescaledb-walg")[
        "thingsboard-timescaledb-walg-receiver"
    ]
    slot = _env(receiver)["WALG_SLOTNAME"]["value"]
    patch = yaml.safe_load(SLOT_PATCH.read_text(encoding="utf-8"))

    assert patch["spec"]["patroni"]["slots"][slot] == {"type": "physical"}
