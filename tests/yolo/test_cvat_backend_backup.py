"""Verify stable CVAT captures, safe restores, and fail-closed regional publication."""

from __future__ import annotations

import hashlib
import io
from pathlib import Path
import subprocess
import tarfile
from typing import Any
import urllib.error
import urllib.request

from botocore.exceptions import ClientError
import pytest
import yaml

from storage.recovery import cvat_backend_backup as backup
from storage.recovery import cvat_backend_publication as publication
from tests.support.cvat_backup_packaging_support import source_tree


def test_capture_and_restore_preserve_bytes_empty_directories_modes_and_timestamps(
    tmp_path: Path,
) -> None:
    """A stable capture restores every file and empty directory with exact modes and
    timestamps.
    """
    source = source_tree(tmp_path)
    archive = tmp_path / "backend.tar.gz"
    rows = backup.capture(source, archive)
    restored = tmp_path / "restored"
    assert backup.restore(archive, restored) == rows
    expected = backup.inventory(restored)
    for original, actual in zip(rows, expected, strict=True):
        assert {k: v for k, v in original.items() if k not in {"uid", "gid"}} == {
            k: v for k, v in actual.items() if k not in {"uid", "gid"}
        }
    assert (restored / "data" / "empty").is_dir()
    with pytest.raises(FileExistsError):
        backup.restore(archive, restored)


@pytest.mark.parametrize(
    "kind", ["file-link", "directory-link", "missing-root", "fifo", "oversize"]
)
def test_inventory_rejects_incomplete_linked_nonregular_and_oversize_sources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    """Reject missing roots, links, nonregular entries, and excess source bytes before
    capture.
    """
    source = source_tree(tmp_path)
    if kind == "file-link":
        (source / "keys" / "link").symlink_to(source / "keys" / "secret.key")
    elif kind == "directory-link":
        (source / "loop").symlink_to(source, target_is_directory=True)
    elif kind == "missing-root":
        (source / "logs").rmdir()
    elif kind == "fifo":
        import os

        os.mkfifo(source / "fifo")
    else:
        monkeypatch.setattr(backup, "MAX_SOURCE_BYTES", 1)
    with pytest.raises(ValueError):
        backup.inventory(source)


def test_changed_source_removes_archive_before_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A changed source removes its partial archive before any publication."""
    source = source_tree(tmp_path)
    original = backup.inventory
    calls = 0

    def change(root: Path) -> list[dict[str, Any]]:
        nonlocal calls
        calls += 1
        if calls == 2:
            (source / "data" / "frame.jpg").write_bytes(b"changed")
        return original(root)

    monkeypatch.setattr(backup, "inventory", change)
    archive = tmp_path / "archive.tar.gz"
    with pytest.raises(ValueError, match="changed during capture"):
        backup.capture(source, archive)
    assert not archive.exists()


@pytest.mark.parametrize(
    "defect", ["traversal", "symlink", "duplicate", "content", "metadata", "huge"]
)
def test_archive_tampering_fails_before_restore_publication(
    tmp_path: Path, defect: str
) -> None:
    """Reject unsafe paths, links, duplicates, changed content, metadata, and excess
    payload before restore.
    """
    archive = tmp_path / "good.tar.gz"
    backup.capture(source_tree(tmp_path), archive)
    corrupt = tmp_path / "bad.tar.gz"
    with tarfile.open(archive, "r:gz") as original, tarfile.open(corrupt, "w:gz") as output:
        for member in original:
            body = original.extractfile(member) if member.isfile() else None
            content = body.read() if body else None
            if member.name == "backend/data/frame.jpg":
                if defect == "traversal":
                    member.name = "../escape"
                elif defect == "symlink":
                    member.type, member.linkname, member.size = tarfile.SYMTYPE, "/escape", 0
                    content = None
                elif defect == "content":
                    content = b"x" * member.size
                elif defect == "metadata":
                    member.uid += 1
                elif defect == "huge":
                    member.size = backup.MAX_SOURCE_BYTES + 1
                    # Verification must reject this header before consuming its payload.
                    output.fileobj.write(member.tobuf(format=tarfile.PAX_FORMAT))
                    break
            output.addfile(member, io.BytesIO(content) if content is not None else None)
            if defect == "duplicate" and member.name == "backend/data/frame.jpg":
                output.addfile(member, io.BytesIO(content))
    destination = tmp_path / "recovered"
    with pytest.raises((ValueError, KeyError, tarfile.TarError)):
        backup.restore(corrupt, destination)
    assert not destination.exists()
    assert not (tmp_path / "escape").exists()


class Client:
    def __init__(self, corrupt: str = "", versioning: str = "Enabled") -> None:
        self.objects: dict[str, bytes] = {}
        self.deleted: list[dict[str, Any]] = []
        self.heads: list[dict[str, Any]] = []
        self.corrupt = corrupt
        self.versioning = versioning

    def get_bucket_versioning(self, **kwargs: Any) -> dict[str, str]:
        return {"Status": self.versioning}

    def put_object(self, **kwargs: Any) -> dict[str, str]:
        assert kwargs["ACL"] == "private" and kwargs["IfNoneMatch"] == "*"
        body = kwargs["Body"]
        self.objects[kwargs["Key"]] = body if isinstance(body, bytes) else body.read()
        return {"VersionId": "version-" + kwargs["Key"]}

    def get_object(self, **kwargs: Any) -> dict[str, Any]:
        assert kwargs["VersionId"] == "version-" + kwargs["Key"]
        content = self.objects[kwargs["Key"]]
        if self.corrupt and kwargs["Key"].endswith(self.corrupt):
            content = b"corrupt"
        return {"Body": io.BytesIO(content)}

    def get_paginator(self, name: str) -> Client:
        assert name == "list_object_versions"
        return self

    def paginate(self, **kwargs: Any) -> list[dict[str, Any]]:
        return [
            {
                "Versions": [
                    {"Key": key, "VersionId": "version-" + key, "IsLatest": True}
                    for key in self.objects
                ]
            }
        ]

    def delete_object(self, **kwargs: Any) -> None:
        self.deleted.append(kwargs)

    def head_object(self, **kwargs: Any) -> dict[str, Any]:
        self.heads.append(kwargs)
        if kwargs in self.deleted:
            raise ClientError(
                {
                    "Error": {"Code": "NoSuchVersion"},
                    "ResponseMetadata": {"HTTPStatusCode": 404},
                },
                "HeadObject",
            )
        return {"VersionId": "version-" + kwargs["Key"]}


def forbid_anonymous(*args: Any, **kwargs: Any) -> None:
    raise urllib.error.HTTPError("https://example", 403, "private", {}, None)


@pytest.mark.parametrize("corrupt", ["", ".age", ".receipt.json"])
@pytest.mark.parametrize("region", ["west", "central", "east"])
def test_only_verified_private_versioned_pairs_can_trigger_retention(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, corrupt: str, region: str
) -> None:
    """Prune prior versions only after private ciphertext and receipt readbacks both pass."""
    monkeypatch.setattr(urllib.request, "urlopen", forbid_anonymous)
    monkeypatch.setattr(publication, "RETAINED_BACKUPS", 1)
    client = Client(corrupt)
    old = publication.PREFIX + "cvat-backend-20261007T060000Z-12345678.tar.gz.age"
    client.objects.update({old: b"old", old + ".receipt.json": b"receipt"})
    archive = tmp_path / (
        "cvat-backend-20261008T060000Z-"
        + hashlib.sha256(b"ciphertext").hexdigest()
        + ".tar.gz.age"
    )
    archive.write_bytes(b"ciphertext")
    if corrupt:
        with pytest.raises(ValueError, match="readback differs"):
            publication.publish(client, archive, [], region)
        assert client.deleted == []
        if corrupt == ".age":
            assert publication.PREFIX + archive.name + ".receipt.json" not in client.objects
    else:
        receipt = publication.publish(client, archive, [], region)
        assert receipt["sha256"] == hashlib.sha256(b"ciphertext").hexdigest()
        assert not receipt["applicationRestoreVerified"]
        assert {row["Key"] for row in client.deleted} == {old, old + ".receipt.json"}
        assert client.heads == (client.deleted if region == "central" else [])


def test_disabled_versioning_prevents_upload(tmp_path: Path) -> None:
    """A destination without enabled versioning cannot receive a backup."""
    client = Client(versioning="Suspended")
    archive = tmp_path / (
        "cvat-backend-20261008T060000Z-"
        + hashlib.sha256(b"ciphertext").hexdigest()
        + ".tar.gz.age"
    )
    archive.write_bytes(b"ciphertext")
    with pytest.raises(ValueError, match="versioning"):
        publication.publish(client, archive, [], "west")
    assert not client.objects


def test_retention_preserves_foreign_orphan_and_legacy_objects(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Retention removes only complete owned pairs and preserves unrelated or incomplete
    objects.
    """
    monkeypatch.setattr(publication, "RETAINED_BACKUPS", 1)
    current = "cvat-backend-20261008T060000Z-12345678.tar.gz.age"
    older = "cvat-backend-20261007T060000Z-12345678.tar.gz.age"
    versions = [
        {
            "Key": publication.PREFIX + name + suffix,
            "VersionId": name + suffix,
            "IsLatest": True,
        }
        for name in [current, older]
        for suffix in ["", ".receipt.json"]
    ]
    versions += [
        {"Key": key, "VersionId": "protected", "IsLatest": True}
        for key in [
            publication.PREFIX + "foreign",
            publication.PREFIX + "cvat-backend-20261006T060000Z-12345678.tar.gz.age",
            "_backups/cvat_backend/v1/cvat-backend-20261007T172202Z.tar.gz.age",
        ]
    ]
    assert {
        row["Key"]
        for row in publication.SERIES.retention_plan(
            versions, current, publication.RETAINED_BACKUPS
        )
    } == {
        publication.PREFIX + older,
        publication.PREFIX + older + ".receipt.json",
    }
    with pytest.raises(ValueError, match="missing"):
        publication.SERIES.retention_plan([], current, publication.RETAINED_BACKUPS)


def test_failed_encryption_removes_partial_ciphertext(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Failed encryption removes partial ciphertext and cannot publish it."""
    recipient = tmp_path / "recipient"
    recipient.write_bytes(b"public recipient")
    monkeypatch.setattr(publication, "RECIPIENT_SHA256", backup.digest(recipient))
    destination = tmp_path / "encrypted.age"

    def failed(*args: Any, **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        destination.write_bytes(b"partial")
        return subprocess.CompletedProcess(args[0], 1, b"", b"failure")

    monkeypatch.setattr(publication.subprocess, "run", failed)
    with pytest.raises(ValueError, match="encryption failed"):
        publication.encrypt(tmp_path / "archive", recipient, destination)
    assert not destination.exists()


def test_cronjobs_pin_read_only_source_and_bounded_nonprivileged_execution() -> None:
    """Every regional backup pins its image, read-only West source, and bounded
    nonprivileged execution.
    """
    docs = list(yaml.safe_load_all(Path("storage/k8s/cvat-backend-backup.yaml").read_text()))
    assert {doc["metadata"]["name"] for doc in docs} == {
        "cvat-backend-backup-" + region for region in ["west", "central", "east"]
    }
    for doc in docs:
        spec = doc["spec"]
        assert spec["concurrencyPolicy"] == "Forbid" and spec["timeZone"] == "Etc/UTC"
        pod = spec["jobTemplate"]["spec"]["template"]["spec"]
        assert pod["nodeSelector"]["topology.kubernetes.io/region"] == "us-west"
        assert not pod["automountServiceAccountToken"] and not pod.get("tolerations")
        assert pod["securityContext"]["runAsUser"] == 1000
        container = pod["containers"][0]
        assert "@sha256:" in container["image"]
        assert container["resources"]["limits"] == container["resources"]["requests"]
        volumes = {row["name"]: row for row in pod["volumes"]}
        assert volumes["source"]["persistentVolumeClaim"] == {
            "claimName": "cvat-backend-data-west-v1",
            "readOnly": True,
        }
        mounts = {row["name"]: row for row in container["volumeMounts"]}
        assert mounts["source"]["readOnly"]


def test_cronjobs_save_failure_logs_without_sending_messages() -> None:
    """Each regional backup saves its failed command log to S3 and sends no alert."""
    docs = list(yaml.safe_load_all(Path("storage/k8s/cvat-backend-backup.yaml").read_text()))
    reference = yaml.safe_load(Path("yolo/k8s/cvat-postgres-tls-health.yaml").read_text())
    runtime = reference["spec"]["jobTemplate"]["spec"]["template"]["spec"]["initContainers"][0]
    for doc in docs:
        pod = doc["spec"]["jobTemplate"]["spec"]["template"]["spec"]
        (install,) = pod["initContainers"]
        assert install["name"] == "install-failure-archive"
        assert install["image"] == runtime["image"] and "@sha256:" in install["image"]
        assert install["command"] == runtime["command"]
        (container,) = pod["containers"]
        assert container["command"] == [
            "python3",
            "/failure-code/failure-logging.pyz",
            "--",
            "python3",
            "-u",
            "-m",
            "storage.recovery.cvat_backend_backup",
            "backup",
        ]
        env = {row["name"]: row for row in container["env"]}
        assert env["SEND_FAILURE_ALERTS"]["value"] == "0"
        assert env["PERSIST_FAILURE_LOGS"]["value"] == "1"
        assert env["PERSIST_COMMAND_LOGS_ONLY"]["value"] == "1"
        redacted = env["PERSIST_LOG_REDACT_ENV"]["value"].split(",")
        assert {"AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"} <= set(redacted)
        mounts = {row["name"]: row for row in container["volumeMounts"]}
        assert mounts["failure-code"] == {
            "name": "failure-code",
            "mountPath": "/failure-code",
            "readOnly": True,
        }
        assert mounts["scratch"]["mountPath"] == "/tmp"


def test_existing_capture_and_ciphertext_are_preserved(tmp_path: Path) -> None:
    """Existing archive and ciphertext paths remain intact when another capture or
    encryption is rejected.
    """
    source = source_tree(tmp_path)
    existing = tmp_path / "existing"
    existing.write_bytes(b"preserve")
    with pytest.raises(FileExistsError):
        backup.capture(source, existing)
    with pytest.raises(FileExistsError):
        publication.encrypt(source, tmp_path / "absent-recipient", existing)
    assert existing.read_bytes() == b"preserve"


@pytest.mark.parametrize("digest_length", [8, 64])
def test_publish_rejects_different_bytes_under_a_prior_ciphertext_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, digest_length: int
) -> None:
    """Reject different bytes under a prior ciphertext name without conditional PUT support."""
    monkeypatch.setattr(urllib.request, "urlopen", forbid_anonymous)
    original = b"original ciphertext"
    name = (
        "cvat-backend-20261008T060000Z-"
        + hashlib.sha256(original).hexdigest()[:digest_length]
        + ".tar.gz.age"
    )
    archive = tmp_path / name
    archive.write_bytes(b"different ciphertext")
    client = Client()
    key = publication.PREFIX + name
    client.objects[key] = original
    with pytest.raises(ValueError, match="ciphertext name"):
        publication.publish(client, archive, [], "east")
    assert client.objects[key] == original
    assert not client.deleted


def test_cronjobs_replace_a_pod_that_node_loss_evicts() -> None:
    """A node that fails during a backup gets a replacement Pod, not a failed daily run."""
    docs = list(yaml.safe_load_all(Path("storage/k8s/cvat-backend-backup.yaml").read_text()))
    for doc in docs:
        job = doc["spec"]["jobTemplate"]["spec"]
        assert job["backoffLimit"] == 0
        # The taint manager marks an evicted Pod DisruptionTarget=True. A backup command that
        # exits nonzero still fails the Job at once.
        assert job["podFailurePolicy"] == {
            "rules": [
                {
                    "action": "Ignore",
                    "onPodConditions": [{"type": "DisruptionTarget", "status": "True"}],
                }
            ]
        }
        assert job["template"]["spec"]["restartPolicy"] == "Never"
