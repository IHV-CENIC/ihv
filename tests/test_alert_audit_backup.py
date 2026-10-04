"""Protect prior regional archives when an export, verification, or retention step fails."""

from __future__ import annotations

import io
from pathlib import Path
import subprocess
from typing import Any

import pytest

from storage.recovery import alert_audit_backup as backup


def _versions(name: str) -> list[dict[str, Any]]:
    return [
        {
            "Key": backup.PREFIX + name + suffix,
            "VersionId": "version-" + suffix,
            "IsLatest": True,
        }
        for suffix in ("", ".receipt.json")
    ]


def test_retention_protects_current_pair_recent_history_and_unknown_files() -> None:
    """Prune complete owned pairs by explicit version while sparing partial or foreign data."""
    names = [f"alert-audit-20261003T{hour:02}0000Z-12345678.dump.age" for hour in range(8)]
    current = names[0]
    versions = [item for name in names for item in _versions(name)]
    versions += [
        {"Key": backup.PREFIX + names[1], "VersionId": "old-version", "IsLatest": False}
    ]
    versions += [
        {
            "Key": backup.PREFIX + "alert-audit-20261003T090000Z-12345678.dump.age",
            "VersionId": "orphan",
            "IsLatest": True,
        },
        {"Key": backup.PREFIX + "unrecognized", "VersionId": "foreign", "IsLatest": True},
        {"Key": "other/" + names[1], "VersionId": "outside", "IsLatest": True},
    ]
    removed = backup.retention_plan(versions, current, keep=3)
    assert {v["Key"] for v in removed} == {
        backup.PREFIX + name + suffix
        for name in names[1:6]
        for suffix in ("", ".receipt.json")
    }
    assert {v["VersionId"] for v in removed} == {
        "version-",
        "version-.receipt.json",
        "old-version",
    }
    assert all(set(v) == {"Key", "VersionId"} for v in removed)


@pytest.mark.parametrize(
    "current,keep",
    [
        ("unknown", 30),
        ("alert-audit-20261003T000000Z-12345678.dump.age", 0),
        ("alert-audit-20261003T000000Z-12345678.dump.age", 30),
    ],
)
def test_retention_refuses_missing_current_pair_or_invalid_request(
    current: str, keep: int
) -> None:
    """Require a complete current pair before any deletion can be planned."""
    with pytest.raises(ValueError):
        backup.retention_plan([], current, keep)


@pytest.mark.parametrize("actual", [b"truncated", b"incorrect content"])
def test_corrupt_remote_readback_closes_stream_and_rejects_success(actual: bytes) -> None:
    """A completed upload cannot qualify a backup when full remote bytes differ."""
    body = io.BytesIO(actual)

    class Client:
        def get_object(self, **kwargs: Any) -> dict[str, Any]:
            assert kwargs == {"Bucket": backup.BUCKET, "Key": "key"}
            return {"Body": body}

    with pytest.raises(ValueError, match="readback differs"):
        backup.verify_object(Client(), "key", b"expected content")
    assert body.closed


def test_verified_readback_accepts_ciphertext_file(tmp_path: Path) -> None:
    """Compare full file content and close the remote response after a matching download."""
    archive = tmp_path / "ciphertext"
    archive.write_bytes(b"age-encryption.org/v1\nexample")
    body = io.BytesIO(archive.read_bytes())

    class Client:
        def get_object(self, **kwargs: Any) -> dict[str, Any]:
            return {"Body": body}

    backup.verify_object(Client(), "key", archive)
    assert body.closed


def test_failed_upload_readback_never_publishes_receipt_or_prunes(tmp_path: Path) -> None:
    """Preserve old backups and omit success metadata after corrupt readback."""
    archive = tmp_path / "alert-audit-20261003T000000Z-12345678.dump.age"
    archive.write_bytes(b"ciphertext")
    calls = []

    class Client:
        def upload_file(self, *args: Any, **kwargs: Any) -> None:
            calls.append("upload")
            assert kwargs["ExtraArgs"] == {"ACL": "private"}

        def get_object(self, **kwargs: Any) -> dict[str, Any]:
            return {"Body": io.BytesIO(b"corrupt")}

        def put_object(self, **kwargs: Any) -> None:
            calls.append("receipt")

        def get_paginator(self, name: str) -> None:
            calls.append("retention")

    with pytest.raises(ValueError):
        backup.publish(Client(), archive, {}, "east")
    assert calls == ["upload"]


@pytest.mark.parametrize("failure", ["dump", "encrypt", "diagnostics", "timeout"])
def test_pipeline_failure_removes_partial_ciphertext_and_stops_processes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    """Do not retain an archive when either child fails, warns, or exceeds its timeout."""
    recipient = (
        Path(__file__).resolve().parents[1]
        / "storage/recovery/chirpstack-archive-backup-recipient.txt"
    )
    destination = tmp_path / "partial.dump.age"
    children = []

    class Process:
        stdout = io.BytesIO()
        killed = False

        def __init__(self, args: list[str], **kwargs: Any):
            self.kind = args[0]
            self.stopped = False
            children.append(self)
            if self.kind == "age":
                kwargs["stdout"].write(b"partial ciphertext")
            if failure == "diagnostics" and self.kind == "pg_dump":
                kwargs["stderr"].write(
                    b"warning: diagnostic-db-secret diagnostic-s3-secret\n" + b"x" * 4096
                )

        def wait(self, timeout: int | None = None) -> int:
            if failure == "timeout" and timeout and not self.killed:
                raise subprocess.TimeoutExpired(self.kind, timeout)
            self.stopped = True
            return int(
                (failure == "dump" and self.kind == "pg_dump")
                or (failure == "encrypt" and self.kind == "age")
            )

        def poll(self) -> int | None:
            return 0 if self.stopped else None

        def kill(self) -> None:
            self.killed = True

    monkeypatch.setattr(backup.subprocess, "Popen", Process)
    monkeypatch.setenv("PGPASSWORD", "diagnostic-db-secret")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "diagnostic-s3-secret")
    with pytest.raises((RuntimeError, subprocess.TimeoutExpired)) as failure_info:
        backup.encrypt_dump("snapshot", recipient, destination)
    if failure != "timeout":
        message = str(failure_info.value)
        assert f"pg_dump={int(failure == 'dump')}" in message
        assert f"age={int(failure == 'encrypt')}" in message
        assert len(message) < 1200
        assert "diagnostic-db-secret" not in message
        assert "diagnostic-s3-secret" not in message
        if failure == "diagnostics":
            assert "warning:" in message and message.count("<REDACTED>") == 2
    assert not destination.exists()
    assert len(children) == 2 and all(child.stopped for child in children)
    if failure == "timeout":
        assert all(child.killed for child in children)


@pytest.mark.parametrize(
    "privacy_status,corrupt_receipt", [(403, False), (403, True), (200, False), (401, False)]
)
def test_publish_requires_private_archive_and_verified_receipt_before_retention(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, privacy_status: int, corrupt_receipt: bool
) -> None:
    """Require private, verified archive bytes and a receipt before retention."""
    import urllib.error
    import urllib.request
    from contextlib import nullcontext

    archive = tmp_path / "alert-audit-20261003T000000Z-12345678.dump.age"
    archive.write_bytes(b"ciphertext")
    calls: list[str] = []
    stored: dict[str, bytes] = {}
    current = archive.name
    old = "alert-audit-20261001T000000Z-12345678.dump.age"
    newer = "alert-audit-20261002T000000Z-12345678.dump.age"
    versions = _versions(old) + _versions(newer) + _versions(current)

    class Client:
        def upload_file(self, file: str, bucket: str, key: str, **kwargs: Any) -> None:
            assert kwargs["ExtraArgs"] == {"ACL": "private"}
            stored[key] = Path(file).read_bytes()

        def get_object(self, **kwargs: Any) -> dict[str, Any]:
            data = stored[kwargs["Key"]]
            if corrupt_receipt and kwargs["Key"].endswith(".receipt.json"):
                data = b"corrupt"
            return {"Body": io.BytesIO(data)}

        def put_object(self, **kwargs: Any) -> None:
            assert kwargs["ACL"] == "private"
            calls.append("receipt")
            stored[kwargs["Key"]] = kwargs["Body"]

        def get_paginator(self, name: str) -> Any:
            assert name == "list_object_versions"
            calls.append("retention")
            return self

        def paginate(self, **kwargs: Any) -> list[dict[str, Any]]:
            return [{"Versions": versions}]

        def delete_object(self, **kwargs: Any) -> None:
            assert set(kwargs) == {"Bucket", "Key", "VersionId"}
            assert kwargs["Key"].startswith(backup.PREFIX + old)
            calls.append("delete-version")

    def anonymous(*args: Any, **kwargs: Any) -> Any:
        if privacy_status == 200:
            return nullcontext()
        raise urllib.error.HTTPError("https://test", privacy_status, "denied", {}, None)

    monkeypatch.setattr(urllib.request, "urlopen", anonymous)
    plan = backup.retention_plan
    monkeypatch.setattr(
        backup, "retention_plan", lambda versions, current: plan(versions, current, keep=2)
    )
    if privacy_status == 403 and not corrupt_receipt:
        result = backup.publish(Client(), archive, {}, "east")
        assert result["remoteVerified"] is True and result["removedObjectVersions"] == 2
        assert calls == ["receipt", "retention", "delete-version", "delete-version"]
    else:
        with pytest.raises(ValueError):
            backup.publish(Client(), archive, {}, "east")
        assert "retention" not in calls and "delete-version" not in calls


def test_backup_prefix_excludes_public_map_and_upload_namespaces() -> None:
    """Keep private archives outside the West policy's anonymous data prefixes."""
    assert backup.PREFIX == "_backups/ihv_alert_audit/v1/"
    assert not backup.PREFIX.startswith(("IHV/", "IHV_UPLOAD/_unsorted/"))
