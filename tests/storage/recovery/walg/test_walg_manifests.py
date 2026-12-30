"""Contracts of the WAL-G archiver manifests of our West PostgreSQL databases."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[4]
MANIFESTS = {
    "cvat-postgres-walg": ROOT / "vision/cvat/k8s/cvat-postgres-walg.yaml",
    "ihv-alert-audit-postgres-walg": ROOT / "k8s/monitoring/alert-audit-postgres-walg.yaml",
    "label-studio-postgres-walg": ROOT
    / "vision/label-studio/k8s/label-studio-postgres-walg.yaml",
    "map-postgis-west-walg": ROOT / "map/k8s/postgis-west-walg.yaml",
    "thingsboard-native-postgres-walg": ROOT
    / "sensors/thingsboard/k8s/native/postgres-walg.yaml",
    "thingsboard-timescaledb-walg": ROOT / "sensors/influxdb/runtime/timescaledb-walg.yaml",
}
# The CloudNativePG Cluster that each archive streams from, by manifest and Cluster name.
CNPG_WRITERS = {
    "ihv-alert-audit-postgres-walg": (
        ROOT / "k8s/monitoring/alert-audit-postgres.yaml",
        "ihv-alert-audit-postgres",
    ),
    "label-studio-postgres-walg": (
        ROOT / "vision/label-studio/k8s/label-studio-postgres.yaml",
        "label-studio-postgres",
    ),
    "map-postgis-west-walg": (
        ROOT / "map/k8s/postgis-west-recovery-20261002.yaml",
        "map-postgis-west-recovery-20261002",
    ),
    "thingsboard-native-postgres-walg": (
        ROOT / "sensors/thingsboard/k8s/native/00-postgres.yaml",
        "thingsboard-native-postgres",
    ),
}
SIZE_UNITS = {"MB": 2**20, "GB": 2**30, "Mi": 2**20, "Gi": 2**30}
SLOT_PATCH = ROOT / "sensors/influxdb/runtime/timescaledb-replication-source.patch.yaml"
IMAGE_PREFIX = "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-wal-g@sha256:"
# Settings that pick the database, the slot, and the archive. All three workloads share them.
SHARED_PREFIXES = ("PG", "WALG_SLOTNAME", "WALG_COMPRESSION_METHOD", "WALG_S3_PREFIX", "AWS_")
# Settings that pick the archive alone. The retention containers read the archive, not the
# database.
ARCHIVE_PREFIXES = ("WALG_COMPRESSION_METHOD", "WALG_S3_PREFIX", "AWS_")
# The PostgreSQL major of each writer, which its restore check must run. The CloudNativePG
# writers also name it in their image tag. The CVAT writer runs ihv-cvat-postgres 18.6, and
# TimescaleDB West runs PostgreSQL 16 in the Spilo image of its writer patch.
WRITER_MAJOR = {
    "cvat-postgres-walg": "18",
    "ihv-alert-audit-postgres-walg": "18",
    "label-studio-postgres-walg": "18",
    "map-postgis-west-walg": "18",
    "thingsboard-native-postgres-walg": "16",
    "thingsboard-timescaledb-walg": "16",
}
# The data volume of the writers that have no CloudNativePG Cluster in the repository: the
# CVAT Helm value postgresql.primary.persistence.size, and the live TimescaleDB West volume.
WRITER_DATA_SIZE = {"cvat-postgres-walg": "20Gi", "thingsboard-timescaledb-walg": "100Gi"}
TIMESCALEDB_WRITER_PATCH = ROOT / "sensors/influxdb/runtime/timescaledb-writer.patch.yaml"
CVAT_VALUES = ROOT / "vision/cvat/k8s/cvat-values.yaml"
NODE_REGISTRY = ROOT / "k8s/config/cluster-node-exclusions.json"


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
def test_each_archive_has_a_receiver_backup_check_and_retention(name: str) -> None:
    """Declare the receiver, backup, check, scratch claim, and retention, in that order."""
    workloads = _workloads(name)

    assert [(w["kind"], key) for key, w in workloads.items()] == [
        ("Deployment", f"{name}-receiver"),
        ("CronJob", f"{name}-backup"),
        ("CronJob", f"{name}-check"),
        ("PersistentVolumeClaim", f"{name}-retention-scratch"),
        ("CronJob", f"{name}-retention"),
    ]
    receiver, backup, check = (
        workloads[f"{name}-{kind}"] for kind in ("receiver", "backup", "check")
    )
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
    workloads = _workloads(name)
    receiver, backup, check = (
        workloads[f"{name}-{kind}"] for kind in ("receiver", "backup", "check")
    )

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
def test_the_walsender_of_the_archive_waits_60_seconds_for_a_reply(name: str) -> None:
    """Give the archive's own walsender 60 s, so a throttled receiver keeps its stream.

    A CloudNativePG writer ends a walsender after 5 s without a reply. WAL-G 3.0.10 passes
    PGOPTIONS to the server, and the server applies it to that walsender alone.
    """
    env = _env(_workloads(name)[f"{name}-receiver"])

    assert env["PGOPTIONS"]["value"].split() == ["-c", "wal_sender_timeout=60s"]


@pytest.mark.parametrize("name", sorted(MANIFESTS))
def test_one_receiver_holds_the_slot_and_a_stale_one_restarts(name: str) -> None:
    """Run one receiver with Recreate, and restart it when the primary's slot is not active.

    The probe runs each 5 minutes: a run each 30 s throttled the CPU of the receiver. A lost
    slot restarts it within 15 minutes, the period of the 15-minute check.
    """
    receiver = _workloads(name)[f"{name}-receiver"]
    probe = _container(receiver)["livenessProbe"]

    assert receiver["spec"]["replicas"] == 1
    assert receiver["spec"]["strategy"] == {"type": "Recreate"}
    script = probe["exec"]["command"][-1]
    assert "pg_replication_slots" in script
    assert "$WALG_SLOTNAME" in script
    assert probe["periodSeconds"] >= 300
    assert probe["periodSeconds"] * probe["failureThreshold"] <= 900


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
def test_an_evicted_pod_does_not_fail_a_backup_check_or_retention(name: str) -> None:
    """Ignore a Pod that node remediation evicts. Only the backup tries a failed Pod again.

    ``tests/storage/test_backup_retries.py`` gives the slot of each try of the backup.
    """
    for kind in ("backup", "check", "retention"):
        job = _workloads(name)[f"{name}-{kind}"]["spec"]["jobTemplate"]["spec"]

        assert job["backoffLimit"] == (2 if kind == "backup" else 0)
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


def _bytes(size: str) -> int:
    return int(size[:-2]) * SIZE_UNITS[size[-2:]]


def _cluster(name: str) -> dict[str, Any]:
    path, cluster_name = CNPG_WRITERS[name]
    (cluster,) = [
        document
        for document in yaml.safe_load_all(path.read_text(encoding="utf-8"))
        if document["kind"] == "Cluster" and document["metadata"]["name"] == cluster_name
    ]
    return cluster


@pytest.mark.parametrize("name", sorted(CNPG_WRITERS))
def test_a_cloudnativepg_writer_caps_the_archive_slot_below_its_wal_volume(name: str) -> None:
    """Cap the slot's WAL, so a stopped receiver cannot fill the writer's WAL volume."""
    cluster = _cluster(name)
    cluster_name = cluster["metadata"]["name"]
    parameters = cluster["spec"]["postgresql"]["parameters"]
    receiver_host = _env(_workloads(name)[f"{name}-receiver"])["PGHOST"]["value"]

    assert receiver_host.startswith(f"{cluster_name}-rw.{cluster['metadata']['namespace']}.")
    cap = _bytes(parameters["max_slot_wal_keep_size"])
    keep = _bytes(parameters.get("wal_keep_size", "0MB"))
    assert max(cap, keep) <= _bytes(cluster["spec"]["walStorage"]["size"]) // 2


def _retention(name: str) -> dict[str, Any]:
    return _workloads(name)[f"{name}-retention"]


def _steps(workload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    pod = _pod(workload)
    return {step["name"]: step for step in pod["initContainers"] + pod["containers"]}


def _step_env(step: dict[str, Any]) -> dict[str, Any]:
    return {item["name"]: item for item in step["env"]}


@pytest.mark.parametrize("name", sorted(MANIFESTS))
def test_retention_plans_then_restores_then_purges(name: str) -> None:
    """Run plan and restore as init containers, so the purge starts only after both pass."""
    retention = _retention(name)
    pod = _pod(retention)
    steps = _steps(retention)
    image = _container(_workloads(name)[f"{name}-receiver"])["image"]

    assert [step["name"] for step in pod["initContainers"]] == ["plan", "restore"]
    assert [step["name"] for step in pod["containers"]] == ["purge"]
    module = ["python3", "-m", "storage.recovery.walg.walg_retention"]
    assert steps["plan"]["command"][:4] == [*module, "plan"]
    assert steps["purge"]["command"] == [
        *module,
        "purge",
        "--plan=/work/plan.json",
        "--restore=/work/restore.txt",
    ]
    assert steps["restore"]["command"] == ["/bin/sh", "/work/tools/restore_check.sh"]
    assert steps["plan"]["image"] == steps["purge"]["image"] == image
    assert _step_env(steps["plan"])["WALG_RETAIN_DAYS"]["value"] == "30"
    assert _step_env(steps["purge"])["WALG_RETAIN_MIN_BACKUPS"]["value"] == "4"
    purge_work = next(m for m in steps["purge"]["volumeMounts"] if m["name"] == "work")
    assert purge_work["readOnly"] is True


@pytest.mark.parametrize("name", sorted(MANIFESTS))
def test_each_retention_step_reads_the_archive_of_its_receiver(name: str) -> None:
    """Point plan, restore, and purge at the receiver's archive, and keep Go to one thread."""
    receiver_env = _env(_workloads(name)[f"{name}-receiver"])
    archive = {k: v for k, v in receiver_env.items() if k.startswith(ARCHIVE_PREFIXES)}

    for step in _steps(_retention(name)).values():
        env = _step_env(step)
        assert {k: v for k, v in env.items() if k.startswith(ARCHIVE_PREFIXES)} == archive
        assert step["env"][0] == {"name": "GOMAXPROCS", "value": "1"}
        assert not any(key.startswith("PG") for key in env)


@pytest.mark.parametrize("name", sorted(MANIFESTS))
def test_the_restore_runs_the_major_version_of_the_writer(name: str) -> None:
    """Replay each archive with a server of its writer's PostgreSQL major."""
    restore = _steps(_retention(name))["restore"]
    env = _step_env(restore)

    assert env["RESTORE_PG_BIN"]["value"] == f"/usr/lib/postgresql/{WRITER_MAJOR[name]}/bin"
    if name in CNPG_WRITERS:
        tag = _cluster(name)["spec"]["imageName"].split("@")[0].rsplit(":", 1)[1]
        assert tag.split(".")[0] == WRITER_MAJOR[name]
    if name == "thingsboard-timescaledb-walg":
        patch = yaml.safe_load(TIMESCALEDB_WRITER_PATCH.read_text(encoding="utf-8"))
        assert restore["image"] == patch["spec"]["dockerImage"]
        assert env["RESTORE_PRELOAD"]["value"] == "timescaledb"


@pytest.mark.parametrize("name", sorted(MANIFESTS))
def test_the_scratch_claim_fits_the_writer_data_volume(name: str) -> None:
    """Mount a standing West claim at least as large as the writer's data volume.

    NRP admission refuses the ephemeral volume type, so the claim stays between runs.
    """
    (scratch,) = [v for v in _pod(_retention(name))["volumes"] if v["name"] == "scratch"]
    claim_name = scratch["persistentVolumeClaim"]["claimName"]
    claim = _workloads(name)[claim_name]["spec"]
    if name in CNPG_WRITERS:
        writer = _cluster(name)["spec"]["storage"]["size"]
    else:
        writer = WRITER_DATA_SIZE[name]

    assert claim["storageClassName"] == "rook-ceph-block"
    assert _bytes(claim["resources"]["requests"]["storage"]) >= _bytes(writer)


def test_the_cvat_writer_volume_matches_its_helm_value() -> None:
    """Keep the CVAT data size of the scratch test equal to the Helm value it copies."""
    values = yaml.safe_load(CVAT_VALUES.read_text(encoding="utf-8"))

    size = values["postgresql"]["primary"]["persistence"]["size"]
    assert size == WRITER_DATA_SIZE["cvat-postgres-walg"]


def test_the_archives_take_one_day_each_month() -> None:
    """Run each retention once a month on its own day, so two restores never overlap."""
    schedules = [_retention(name)["spec"]["schedule"].split() for name in MANIFESTS]

    assert len({fields[2] for fields in schedules}) == len(MANIFESTS)
    for fields in schedules:
        assert fields[:2] == ["37", "10"]
        assert fields[3:] == ["*", "*"]


@pytest.mark.parametrize("name", sorted(MANIFESTS))
def test_a_retention_run_has_bounded_time_and_resources(name: str) -> None:
    """Start within the hour, end before the deadline, and reserve what each step may use."""
    retention = _retention(name)
    job = retention["spec"]["jobTemplate"]["spec"]

    assert retention["spec"]["concurrencyPolicy"] == "Forbid"
    assert retention["spec"]["startingDeadlineSeconds"] == 3600
    assert _pod(retention)["activeDeadlineSeconds"] == job["activeDeadlineSeconds"] - 60
    for step in _steps(retention).values():
        resources = step["resources"]
        assert resources["requests"] == resources["limits"]
        assert set(resources["limits"]) == {"cpu", "memory", "ephemeral-storage"}


@pytest.mark.parametrize("name", sorted(MANIFESTS))
def test_retention_uses_only_volume_types_that_nrp_admits(name: str) -> None:
    """Use only the volume types that the NRP psp-volume-types policy admits."""
    admitted = {"configMap", "emptyDir", "persistentVolumeClaim", "projected", "secret"}

    for volume in _pod(_retention(name))["volumes"]:
        assert set(volume) - {"name"} <= admitted, volume
    assert _pod(_retention(name))["securityContext"]["fsGroupChangePolicy"] == "OnRootMismatch"


@pytest.mark.parametrize("name", sorted(MANIFESTS))
def test_every_ihv_wal_g_step_runs_as_the_user_of_its_image(name: str) -> None:
    """Run each ihv-wal-g step as UID 26, the one user that the image knows.

    wal-g looks up its user and exits with ``unknown userid`` for any other UID.
    """
    retention = _retention(name)
    pod_user = _pod(retention)["securityContext"]["runAsUser"]

    for step in _steps(retention).values():
        user = step.get("securityContext", {}).get("runAsUser", pod_user)
        if step["image"].startswith(IMAGE_PREFIX):
            assert user == 26, step["name"]


@pytest.mark.parametrize("name", sorted(MANIFESTS))
def test_the_restore_skips_the_fsync_of_each_file_and_resumes_a_cut_read(name: str) -> None:
    """Extract each backup without one fsync per file, and resume an S3 read that is cut.

    On the Ceph block claim, one fsync takes about 0.1 s. A tar part of 1,300 catalog files
    then streams for more than two minutes, and S3 cuts the read. PostgreSQL syncs the data
    directory itself when recovery starts.
    """
    env = _step_env(_steps(_retention(name))["restore"])

    assert env["WALG_TAR_DISABLE_FSYNC"]["value"] == "true"
    assert env["WALG_S3_RANGE_BATCH_ENABLED"]["value"] == "true"


@pytest.mark.parametrize("name", sorted(MANIFESTS))
def test_every_workload_avoids_the_nodes_that_cannot_reach_nrp_s3(name: str) -> None:
    """Keep each receiver and Job off every node of the ``walg-archive`` profile.

    On December 22, TLS to NRP S3 timed out from such a node, and the retention plan hung.
    """
    avoid = set(json.loads(NODE_REGISTRY.read_text())["profiles"]["walg-archive"])

    for workload_name, workload in _workloads(name).items():
        if workload["kind"] == "PersistentVolumeClaim":
            continue
        affinity = _pod(workload)["affinity"]["nodeAffinity"]
        for term in affinity["requiredDuringSchedulingIgnoredDuringExecution"][
            "nodeSelectorTerms"
        ]:
            excluded = {
                host
                for expression in term["matchExpressions"]
                if expression["key"] == "kubernetes.io/hostname"
                and expression["operator"] == "NotIn"
                for host in expression["values"]
            }
            assert avoid <= excluded, workload_name


def _tracked_manifests() -> list[Path]:
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--", "*.yaml", "*.yml"],
        cwd=ROOT,
        capture_output=True,
        check=True,
    ).stdout.decode()
    return [ROOT / name for name in listed.split("\0") if name and not name.startswith("tmp/")]


def test_no_cloudnativepg_manifest_uses_the_barman_archive() -> None:
    """Keep each CloudNativePG Cluster and backup schedule off the in-tree barman archive.

    CloudNativePG 1.31.0 removes it. WAL-G archives the four Clusters that used it.
    """
    users = []
    for path in _tracked_manifests():
        text = path.read_text(encoding="utf-8", errors="replace")
        if "postgresql.cnpg.io" not in text:
            continue
        for document in yaml.safe_load_all(text):
            if not isinstance(document, dict) or document.get("kind") not in {
                "Cluster",
                "ScheduledBackup",
            }:
                continue
            spec = document.get("spec") or {}
            name = f"{path.relative_to(ROOT)}:{document['metadata']['name']}"
            if (spec.get("backup") or {}).get("barmanObjectStore") is not None:
                users.append(name)
            if any(
                "barmanObjectStore" in source for source in spec.get("externalClusters", [])
            ):
                users.append(name)
            if document["kind"] == "ScheduledBackup" and spec.get("method") in {
                None,
                "barmanObjectStore",
            }:
                users.append(name)
    assert users == []
