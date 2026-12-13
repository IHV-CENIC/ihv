"""Exercise snapshot consistency, restore safety, and independent readback."""

import io
import os
from pathlib import Path
import tarfile

import pytest
from botocore.exceptions import ClientError

from storage.recovery.protection import odm_state_backup as backup
from tests.support.k8s_manifest_support import manifest_documents, pod_spec_of


@pytest.fixture
def source(tmp_path):
    root = tmp_path / "source"
    root.mkdir()
    for name in backup.STATE_PATHS[:2]:
        (root / name).write_text('{"candidates": []}')
    (root / backup.STATE_PATHS[2]).mkdir()
    (root / backup.STATE_PATHS[2] / "history.json").write_text('{"state": "failed"}')
    return root


def test_snapshot_round_trip_and_independent_copy(source, tmp_path):
    """Make repeatable snapshots that restore from the published copy into a new directory."""
    archive = tmp_path / "snapshot.tar"
    manifest = backup.snapshot(source, archive)
    second = tmp_path / "second.tar"
    backup.snapshot(source, second)
    assert archive.read_bytes() == second.read_bytes()
    location = backup.publish(archive, str(tmp_path / "independent"))
    for path in source.rglob("*.json"):
        path.unlink()
    destination = tmp_path / "restore"
    assert backup.restore(Path(location), destination) == manifest
    assert (destination / "direct-odm-batch/history.json").read_text() == '{"state": "failed"}'
    with pytest.raises(FileExistsError):
        backup.restore(Path(location), destination)


def test_source_change_rejects_snapshot(source, tmp_path, monkeypatch):
    """Fail the snapshot when the source changes while the archive is written."""
    original = backup.inventory
    calls = 0

    def changed(root):
        nonlocal calls
        calls += 1
        if calls == 2:
            (root / backup.STATE_PATHS[0]).write_text("changed")
        return original(root)

    monkeypatch.setattr(backup, "inventory", changed)
    with pytest.raises(RuntimeError, match="Source changed"):
        backup.snapshot(source, tmp_path / "snapshot.tar")


def test_linked_source_rejected(source, tmp_path):
    """Reject a snapshot when the state source holds a symbolic link."""
    (source / backup.STATE_PATHS[2] / "link").symlink_to(tmp_path)
    with pytest.raises(ValueError, match="Linked"):
        backup.snapshot(source, tmp_path / "snapshot.tar")


def test_unreadable_history_fails_instead_of_omitting_files(source, monkeypatch):
    """Fail the inventory on an unreadable directory instead of skipping its files."""

    def unreadable_walk(*args, **kwargs):
        kwargs["onerror"](PermissionError("history unavailable"))

    monkeypatch.setattr(backup.os, "walk", unreadable_walk)
    with pytest.raises(PermissionError, match="history unavailable"):
        backup.inventory(source)


def test_source_capacity_fails_before_archive_creation(source, tmp_path, monkeypatch):
    """Fail an oversized source before any archive file is created."""
    monkeypatch.setattr(backup, "MAX_SOURCE_BYTES", 1)
    archive = tmp_path / "snapshot.tar"
    with pytest.raises(ValueError, match="backup limit"):
        backup.snapshot(source, archive)
    assert not archive.exists()


def test_local_retention_pins_verified_copy_and_preserves_other_files(tmp_path):
    """Keep the verified archive and the 29 newest others, and leave non-archive files."""
    archives = []
    for index in range(34):
        path = tmp_path / f"{index:064x}.tar"
        path.write_bytes(b"archive")
        os.utime(path, (index, index))
        archives.append(path)
    notes = tmp_path / "notes.txt"
    notes.write_text("keep")
    link = tmp_path / ("e" * 64 + ".tar")
    link.symlink_to(notes)
    backup.retain_versions(str(tmp_path), str(archives[0]))
    assert archives[0].exists()
    assert sum(path.exists() for path in archives) == 30
    assert not any(path.exists() for path in archives[1:5])
    assert notes.read_text() == "keep"
    assert link.is_symlink()


def test_s3_retention_uses_exact_version_ids_and_preserves_verified_copy():
    """Delete old S3 archives only by exact version ID, and keep the verified version."""
    prefix = "managed/"
    current_key = prefix + "0" * 64 + ".tar"
    versions = [
        {"Key": prefix + f"{index:064x}.tar", "VersionId": str(index), "LastModified": index}
        for index in range(34)
    ]

    class VersionedDestination:
        deleted = []

        def head_object(self, **kwargs):
            return {"VersionId": "0"}

        def get_paginator(self, name):
            assert name == "list_object_versions"
            return self

        def paginate(self, **kwargs):
            assert kwargs == {"Bucket": "bucket", "Prefix": prefix}
            return [{"Versions": versions[:20]}, {"Versions": versions[20:]}]

        def delete_object(self, **kwargs):
            self.deleted.append(kwargs)

    client = VersionedDestination()
    backup.retain_versions("s3://bucket/managed", "s3://bucket/" + current_key, client)
    assert {entry["VersionId"] for entry in client.deleted} == {"1", "2", "3", "4"}
    assert all(entry["Bucket"] == "bucket" for entry in client.deleted)


@pytest.mark.parametrize("name", ["../outside", "/absolute", "manifest.json"])
def test_untrusted_archive_does_not_publish(source, tmp_path, name):
    """Restore nothing from an archive with an escaping, absolute, or duplicate member."""
    archive = tmp_path / "snapshot.tar"
    backup.snapshot(source, archive)
    with tarfile.open(archive, "a") as bundle:
        info = tarfile.TarInfo(name)
        info.size = 1
        bundle.addfile(info, io.BytesIO(b"x"))
    destination = tmp_path / "restore"
    with pytest.raises(ValueError):
        backup.restore(archive, destination)
    assert not destination.exists()
    assert not (tmp_path / "outside").exists()


def test_s3_readback_corruption_fails(source, tmp_path):
    """Fail the publish when the S3 readback hash differs from the archive."""

    class CorruptDestination:
        def head_object(self, **kwargs):
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")

        def upload_file(self, path, bucket, key):
            self.content = Path(path).read_bytes()

        def download_file(self, bucket, key, path):
            Path(path).write_bytes(self.content + b"corrupt")

    archive = tmp_path / "snapshot.tar"
    backup.snapshot(source, archive)
    with pytest.raises(ValueError, match="readback hash"):
        backup.publish(archive, "s3://bucket/odm-state", CorruptDestination())


def test_existing_s3_snapshot_is_not_overwritten(source, tmp_path):
    """Read back an S3 snapshot that already exists instead of uploading over it."""
    archive = tmp_path / "snapshot.tar"
    backup.snapshot(source, archive)

    class ExistingDestination:
        def head_object(self, **kwargs):
            return {}

        def download_file(self, bucket, key, path):
            Path(path).write_bytes(archive.read_bytes())

    assert backup.publish(archive, "s3://bucket/odm-state", ExistingDestination()).endswith(
        ".tar"
    )


@pytest.mark.parametrize("published", [True, False])
def test_catalog_verification_checks_restored_approval(source, published):
    """Accept a completed approval only when its catalog record is published."""
    import json

    (source / backup.STATE_PATHS[0]).write_text(
        json.dumps(
            {"candidates": [{"dataset_id": "source-id", "execution": {"state": "completed"}}]}
        )
    )

    class ReadOnlyCatalog:
        def cursor(self):
            return self

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, query, params):
            assert query.startswith("select ")
            assert params == ("source-id",)

        def fetchall(self):
            return [
                (
                    {
                        "processing_state": "published" if published else "draft",
                        "public_asset_uri": "https://example.invalid/cog",
                    },
                )
            ]

    if published:
        assert backup.verify_catalog(source, ReadOnlyCatalog()) == {
            "completed_catalog_matches": 1,
            "failed_preserved": 0,
        }
    else:
        with pytest.raises(ValueError, match="does not match"):
            backup.verify_catalog(source, ReadOnlyCatalog())


def test_destinations_have_independent_jobs_and_readonly_source():
    """Give each backup destination its own CronJob that mounts the West source read-only."""
    path = Path(__file__).parents[4] / "storage/recovery/protection/odm-state-backup.yaml"
    documents = manifest_documents(path)
    claims = {
        item["metadata"]["name"]: item
        for item in documents
        if item["kind"] == "PersistentVolumeClaim"
    }
    jobs = [item for item in documents if item["kind"] == "CronJob"]
    assert set(claims) == {
        "direct-odm-backup-pacific-v1",
        "direct-odm-backup-east-v1",
    }
    assert (
        claims["direct-odm-backup-pacific-v1"]["spec"]["storageClassName"]
        == "rook-cephfs-pacific"
    )
    assert (
        claims["direct-odm-backup-east-v1"]["spec"]["storageClassName"] == "rook-cephfs-east"
    )
    assert {job["metadata"]["name"] for job in jobs} == {
        "direct-odm-state-backup-s3",
        "direct-odm-state-backup-pacific",
        "direct-odm-state-backup-east",
    }
    for job in jobs:
        spec = pod_spec_of(job)
        source_volume = next(v for v in spec["volumes"] if v["name"] == "source")
        assert source_volume["persistentVolumeClaim"]["readOnly"]
        assert (
            source_volume["persistentVolumeClaim"]["claimName"] == "map-dagster-data-west-v1"
        )
        assert job["spec"]["concurrencyPolicy"] == "Forbid"
        container = spec["containers"][0]
        assert "@sha256:" in container["image"]
        source_mount = next(v for v in container["volumeMounts"] if v["name"] == "source")
        assert source_mount["readOnly"]
        assert source_mount["subPath"] == "map-ingestion-west/reports"
        if job["metadata"]["name"].endswith("s3"):
            assert not any(v["name"] == "destination" for v in spec["volumes"])
        else:
            region = job["metadata"]["name"].rsplit("-", 1)[1]
            destination = next(v for v in spec["volumes"] if v["name"] == "destination")
            assert (
                destination["persistentVolumeClaim"]["claimName"]
                == f"direct-odm-backup-{region}-v1"
            )
            assert not any("secretKeyRef" in e.get("valueFrom", {}) for e in container["env"])
