"""Protect prior regional archives when an export, verification, or retention step fails."""

from __future__ import annotations

import io
import json
from pathlib import Path
import subprocess
from typing import Any
from unittest.mock import MagicMock

import pytest

from storage.recovery import alert_audit_backup as backup
from storage.recovery import anonymous_denial


def _configure_source(monkeypatch, region: str, source: str) -> None:
    """Set the shared audit connection prerequisites for an entrypoint test."""
    for name, value in {
        "BACKUP_REGION": region,
        "PGHOST": source,
        "PGSSLMODE": "verify-full",
        "PGDATABASE": "ihv_alert_audit",
        "PGUSER": "ihv_alert_audit",
    }.items():
        monkeypatch.setenv(name, value)


@pytest.mark.parametrize(
    "source",
    [
        "ihv-alert-audit-postgres-rw.ihv-cenic.svc",
        "ihv-alert-audit-postgres-east-rw.ihv-cenic.svc",
    ],
)
def test_main_accepts_each_declared_writer_before_capture(monkeypatch, source: str) -> None:
    """Permit either declared writer without attempting SQL or object publication."""
    _configure_source(monkeypatch, "east", source)
    monkeypatch.setattr(backup.os, "umask", lambda _: 0o022)

    def stop_before_capture(**_: Any) -> None:
        """Stop after configuration checks and before any capture side effect."""
        raise RuntimeError("capture boundary reached")

    monkeypatch.setattr(backup.tempfile, "TemporaryDirectory", stop_before_capture)
    with pytest.raises(RuntimeError, match="capture boundary reached"):
        backup.main()


@pytest.mark.parametrize("source", ["", "map-postgis-east-rw.ihv-cenic.svc", "other.invalid"])
def test_main_rejects_an_undeclared_source_before_capture(monkeypatch, source: str) -> None:
    """Reject another database even when its user and TLS settings look valid."""
    _configure_source(monkeypatch, "west", source)
    with pytest.raises(ValueError, match="Unexpected audit backup source"):
        backup.main()


@pytest.mark.parametrize("region", ["west", "east"])
@pytest.mark.parametrize(
    "connection_state", [(False, False, True), (True, False, True), (False, True, True)]
)
def test_capture_requires_writer_and_records_source_host(
    monkeypatch, capsys, region: str, connection_state: tuple[bool, bool, bool]
) -> None:
    """Reject a mirror or superuser before export and record the accepted writer host."""
    source = "ihv-alert-audit-postgres" + ("-east" if region == "east" else "")
    source += "-rw.ihv-cenic.svc"
    _configure_source(monkeypatch, region, source)
    monkeypatch.setattr(backup.os, "umask", lambda _: 0o022)
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.side_effect = [connection_state, ("snapshot",)]
    monkeypatch.setattr(backup.psycopg2, "connect", lambda **_: connection)
    monkeypatch.setattr(backup, "table_fingerprints", lambda _: {"tables": []})
    export = MagicMock(side_effect=lambda _s, _r, destination: destination.write_bytes(b"age"))
    monkeypatch.setattr(backup, "encrypt_dump", export)
    monkeypatch.setattr(backup.boto3, "client", lambda *_, **__: None)
    publication = MagicMock(side_effect=lambda _c, _a, receipt, _r: receipt)
    monkeypatch.setattr(backup, "publish", publication)
    if connection_state != (False, False, True):
        with pytest.raises(
            ValueError, match="non-superuser TLS connection to the audit writer"
        ):
            backup.main()
        export.assert_not_called()
        publication.assert_not_called()
    else:
        backup.main()
        receipt = json.loads(capsys.readouterr().out)
        assert receipt["sourceHost"] == source
        assert receipt["source"] == "ihv-alert-audit-postgres"
        assert receipt["restoreVerified"] is False
        export.assert_called_once()
        publication.assert_called_once()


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
        Path(__file__).resolve().parents[2]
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
    "privacy_statuses,corrupt_receipt",
    [
        ((403,), False),
        ((403,), True),
        ((200,), False),
        ((401,), False),
        ((503, 503, 403), False),
        ((503, 503, 503, 503), False),
        ((503, 200), False),
    ],
)
def test_publish_requires_private_archive_and_verified_receipt_before_retention(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    privacy_statuses: tuple[int, ...],
    corrupt_receipt: bool,
) -> None:
    """Require private, verified archive bytes and a receipt before retention.

    S3 can answer HTTP 503 Slow Down. The privacy check retries only that answer, and it
    still requires HTTP 403 from the anonymous request.
    """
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

    answers = list(privacy_statuses)
    waits: list[float] = []

    def anonymous(*args: Any, **kwargs: Any) -> Any:
        status = answers.pop(0)
        if status == 200:
            return nullcontext()
        raise urllib.error.HTTPError("https://test", status, "denied", {}, None)

    monkeypatch.setattr(urllib.request, "urlopen", anonymous)
    monkeypatch.setattr(backup.time, "sleep", waits.append)
    plan = backup.retention_plan
    monkeypatch.setattr(
        backup, "retention_plan", lambda versions, current: plan(versions, current, keep=2)
    )
    if privacy_statuses[-1] == 403 and not corrupt_receipt:
        result = backup.publish(Client(), archive, {}, "east")
        assert result["remoteVerified"] is True and result["removedObjectVersions"] == 2
        assert calls == ["receipt", "retention", "delete-version", "delete-version"]
    else:
        with pytest.raises(ValueError):
            backup.publish(Client(), archive, {}, "east")
        assert "retention" not in calls and "delete-version" not in calls
    retries = min(privacy_statuses.count(503), anonymous_denial.ATTEMPTS - 1)
    assert not answers and waits == [1, 2, 4][:retries]


def test_backup_prefix_excludes_public_map_and_upload_namespaces() -> None:
    """Keep private archives outside the West policy's anonymous data prefixes."""
    assert backup.PREFIX == "_backups/ihv_alert_audit/v1/"
    assert not backup.PREFIX.startswith(("IHV/", "IHV_UPLOAD/_unsorted/"))
