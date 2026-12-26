"""Reject mismatched database, backend, or cloud inputs before recovery publication."""

from io import BytesIO
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from datetime import datetime
import json
import subprocess
from threading import Barrier
import urllib.error

from botocore.exceptions import ClientError, ReadTimeoutError
import pytest
import yaml

from storage.recovery.protection import cvat_coordinated_backup as backup


@pytest.mark.parametrize(
    ("state", "category"),
    [
        (None, "connection_unclassified"),
        ("08006", "connection"),
        ("28P01", "authentication"),
        ("53300", "resource"),
        ("57P03", "operator_intervention"),
        ("XX000", "connection_unclassified"),
    ],
)
def test_connection_failure_records_safe_context_and_preserves_error(
    tmp_path, monkeypatch, capsys, state, category
):
    """A failed login records context without connection details or source reads."""

    class ConnectionError(backup.psycopg2.OperationalError):
        @property
        def pgcode(self):
            return state

    error = ConnectionError("password=private host=private user=private")

    def connect(**kwargs):
        assert kwargs == {"connect_timeout": 5}
        raise error

    monkeypatch.setattr(backup.psycopg2, "connect", connect)
    monkeypatch.setattr(backup, "require_idle", lambda: None)
    monkeypatch.setenv("POD_NODE_NAME", "test-node")
    with pytest.raises(ConnectionError) as caught:
        backup.capture(tmp_path / "absent-source", object(), tmp_path / "capture")
    assert caught.value is error
    output = capsys.readouterr()
    assert not output.out and "private" not in output.err
    record = json.loads(output.err)
    assert record["event"] == "database_connection_failed"
    assert record["category"] == category and record["sqlstate"] == state
    assert record["node"] == "test-node"
    assert datetime.fromisoformat(record["finishedAt"]) >= datetime.fromisoformat(
        record["startedAt"]
    )
    assert not list((tmp_path / "capture").iterdir())


@pytest.mark.parametrize(
    "fault", ["LLEN", "rq:wip:", "rq:scheduled:", "rq:deferred:", "registry", "name"]
)
def test_idle_gate_rejects_pending_work_and_changed_queue_registry(monkeypatch, fault):
    """Pending queue work or a changed queue registry fails the idle gate."""
    connection = SimpleNamespace(
        settimeout=lambda seconds: None, makefile=lambda mode: nullcontext(object())
    )
    monkeypatch.setattr(
        backup.socket, "create_connection", lambda *args, **kwargs: nullcontext(connection)
    )
    monkeypatch.setenv("CVAT_REDIS_INMEM_PASSWORD", "synthetic")

    def command(stream, operation, *arguments):
        if operation == "AUTH":
            return "OK"
        if operation == "SCARD":
            return len(backup.QUEUE_NAMES) + int(fault == "registry")
        if operation == "SISMEMBER":
            return int(fault != "name")
        return int(operation == fault or arguments[0].startswith(fault))

    monkeypatch.setattr(backup, "redis_scalar_command", command)
    with pytest.raises(ValueError):
        backup.require_idle()


class Source:
    def __init__(self, fault=None):
        self.fault = fault

    def head_object(self, **request):
        return {"VersionId": "v1", "ContentLength": 3}

    def get_object(self, **request):
        return {
            "VersionId": "wrong" if self.fault == "version" else "v1",
            "Body": BytesIO(
                b"ab" if self.fault == "short" else b"abcd" if self.fault == "long" else b"abc"
            ),
        }


@pytest.mark.parametrize("fault", ["version", "short", "long"])
def test_pin_versions_rejects_wrong_or_incomplete_bodies(fault):
    """A body with another version or a length other than the listed size is rejected."""
    with pytest.raises(ValueError):
        backup.pin_versions(Source(fault), ["_cvat/frame.png"])


def test_pin_versions_checks_total_size_before_reading_bodies(monkeypatch):
    """A capture over the transfer budget must stop before any download."""
    monkeypatch.setattr(backup.cloud, "MAX_TOTAL_BYTES", 5)

    class OversizeSource(Source):
        def get_object(self, **request):
            pytest.fail("Oversize inventory began downloading bodies")

    with pytest.raises(ValueError, match="dependencies exceed their byte limit"):
        backup.pin_versions(OversizeSource(), ["_cvat/a.png", "_cvat/b.png"])


def test_pin_versions_hashes_four_bodies_in_parallel_and_keeps_inventory_order():
    """Parallel reads must return ordered entries for the exact pinned versions."""
    body_readers = Barrier(4)
    keys = [f"_cvat/{idx}.png" for idx in range(4)]

    class ParallelSource(Source):
        def get_object(self, **request):
            assert request["VersionId"] == "v1"
            body_readers.wait(timeout=3)
            return super().get_object(**request)

    rows = backup.pin_versions(ParallelSource(), keys)
    assert [row["key"] for row in rows] == keys
    assert {row["versionId"] for row in rows} == {"v1"}
    assert {row["sha256"] for row in rows} == {
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    }


def test_capture_detects_backend_write_and_revert(tmp_path):
    """Equal bytes and restored modification times do not hide a changed inode."""
    source = tmp_path / "source"
    source.mkdir()
    for name in backup.backend.ROOTS:
        (source / name).mkdir()
    file = source / "data/frame.png"
    file.write_bytes(b"abc")
    before = backup.backend_state(source)
    replacement = file.with_suffix(".new")
    replacement.write_bytes(b"abc")
    replacement.replace(file)
    import os

    for row, _, _ in reversed(before):
        os.utime(source / row["path"], ns=(row["mtime_ns"], row["mtime_ns"]))
    assert backup.backend.inventory(source) == [row[0] for row in before]
    assert backup.backend_state(source) != before


@pytest.mark.parametrize("fault", ["database", "backend", "cloud"])
def test_run_cannot_publish_after_a_capture_change(tmp_path, monkeypatch, fault):
    """The actual orchestration stops before copy or completion-receipt publication."""
    state = {"tables": [{"table": "engine_task", "sha256": "before"}]}
    snapshots = iter(
        [
            (state, ["_cvat/a"], "1"),
            (state, ["_cvat/a"], "2"),
            ({"tables": []} if fault == "database" else state, ["_cvat/a"], "3"),
        ]
    )
    monkeypatch.setattr(backup, "_snapshot", lambda connection: next(snapshots))
    monkeypatch.setattr(backup, "require_idle", lambda: None)
    monkeypatch.setattr(
        backup.psycopg2,
        "connect",
        lambda **kw: SimpleNamespace(rollback=lambda: None, close=lambda: None),
    )
    versions = [{"key": "_cvat/a", "versionId": "v1", "bytes": 3, "sha256": "a" * 64}]
    monkeypatch.setattr(backup, "pin_versions", lambda *args: versions)
    file_states = iter([[1], [2] if fault == "backend" else [1]])
    monkeypatch.setattr(backup, "backend_state", lambda *args: next(file_states))
    monkeypatch.setattr(
        backup.backend, "capture", lambda source, dest: dest.write_bytes(b"abc")
    )
    monkeypatch.setattr(
        backup.subprocess,
        "run",
        lambda command, **kwargs: kwargs["stdout"].write(b"native dump"),
    )
    source = Source()
    if fault == "cloud":
        source.head_object = lambda **kw: {"VersionId": "v2", "ContentLength": 3}
    monkeypatch.setattr(
        backup.cloud,
        "copy_inventory",
        lambda *args: pytest.fail("Changed capture attempted publication"),
    )
    with pytest.raises(ValueError, match="changed"):
        backup.run(tmp_path, source, object(), tmp_path)


@pytest.mark.parametrize("fault", ["capture", "copy", "publish"])
def test_run_logs_each_stage_before_it_starts(tmp_path, monkeypatch, capsys, fault):
    """A failed run shows the last stage that started, so its log locates the fault."""
    failure = urllib.error.URLError(TimeoutError("timed out"))

    def step(name, result=None):
        def call(*args):
            if fault == name:
                raise failure
            return result

        return call

    def capture(source, client, destination):
        step("capture")()
        destination.mkdir()
        (destination / "cloud-inventory.json").write_text("[]")
        return {}

    monkeypatch.setattr(backup, "capture", capture)
    monkeypatch.setattr(backup.cloud, "copy_inventory", step("copy", {}))
    monkeypatch.setattr(
        backup.publication, "encrypt", lambda archive, recipient, out: out.write_bytes(b"")
    )
    monkeypatch.setattr(backup.cloud, "publish_bundle", step("publish"))
    with pytest.raises(urllib.error.URLError):
        backup.run(tmp_path, object(), object(), tmp_path)
    output = capsys.readouterr()
    records = [json.loads(line) for line in output.err.splitlines()]
    assert not output.out
    assert {record["event"] for record in records} == {"stage"}
    stages = [record["stage"] for record in records]
    assert stages == ["capture", "copy", "publish"][: stages.index(fault) + 1]
    assert stages[-1] == fault
    assert all(datetime.fromisoformat(record["startedAt"]) for record in records)


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (
            urllib.error.URLError(TimeoutError("timed out to private-host")),
            {"errorType": "URLError", "reason": "TimeoutError"},
        ),
        (
            urllib.error.URLError(ConnectionResetError(104, "reset by private-host")),
            {"errorType": "URLError", "reason": "ConnectionResetError", "errno": 104},
        ),
        (
            urllib.error.URLError("private-host refused"),
            {"errorType": "URLError"},
        ),
        (
            ClientError(
                {"Error": {"Code": "SlowDown", "Message": "private-key"}}, "HeadObject"
            ),
            {"errorType": "ClientError", "operation": "HeadObject", "code": "SlowDown"},
        ),
        (
            # A stalled S3 body read has a response attribute of None (December 26).
            ReadTimeoutError(endpoint_url="https://private-host", error="private-key"),
            {"errorType": "ReadTimeoutError"},
        ),
        (
            ValueError("CVAT source changed during the capture"),
            {"errorType": "ValueError", "error": "CVAT source changed during the capture"},
        ),
        (OSError(28, "private-path"), {"errorType": "OSError", "errno": 28}),
        (
            subprocess.CalledProcessError(
                1,
                ["pg_dump", "--format=custom", "--snapshot=private-snapshot"],
                stderr=b"pg_dump: warning: first\nsecond\n\n"
                b'pg_dump: error: connection to server at "private-host" (10.1.2.3), '
                b"port 5432 failed: SSL SYSCALL error: EOF detected\n"
                b'pg_dump: detail: invalid snapshot identifier: "private-snapshot"\n',
            ),
            {
                "errorType": "CalledProcessError",
                "command": "pg_dump",
                "exitCode": 1,
                "stderr": [
                    "second",
                    'pg_dump: error: connection to server at "<name>" (<address>), '
                    "port 5432 failed: SSL SYSCALL error: EOF detected",
                    'pg_dump: detail: invalid snapshot identifier: "<name>"',
                ],
            },
        ),
        (
            subprocess.TimeoutExpired(["pg_dumpall", "--roles-only"], 120),
            {"errorType": "TimeoutExpired", "command": "pg_dumpall", "stderr": []},
        ),
    ],
)
def test_failure_record_keeps_a_safe_cause(error, expected):
    """The exit line names the cause class without hosts, keys, or SDK messages."""
    record = backup.failure_record(error)
    assert record == expected
    assert "private" not in json.dumps(record) and "10.1.2.3" not in json.dumps(record)


def test_failure_record_bounds_each_stderr_line():
    """A long native error line cannot fill the exit message."""
    error = subprocess.CalledProcessError(1, ["pg_dump"], stderr=b"x" * 1000)
    assert backup.failure_record(error)["stderr"] == ["x" * 240]


def test_manifest_keeps_source_readonly_and_credentials_projected():
    """The backup Pod mounts the source read-only, verifies TLS, and holds no identity key."""
    root = Path(__file__).resolve().parents[4]
    job = yaml.safe_load((root / "storage/k8s/cvat-coordinated-backup.yaml").read_text())
    # The schedule runs since its qualification on October 11.
    assert job["spec"]["suspend"] is False
    template = job["spec"]["jobTemplate"]["spec"]
    pod = template["template"]["spec"]
    assert not pod["automountServiceAccountToken"]
    source = next(v for v in pod["volumes"] if v["name"] == "source")
    assert source["persistentVolumeClaim"]["readOnly"]
    ca = next(v for v in pod["volumes"] if v["name"] == "postgres-ca")
    assert ca["secret"]["items"] == [{"key": "ca.crt", "path": "ca.crt"}]
    env = {item["name"]: item for item in pod["containers"][0]["env"]}
    assert env["PGSSLMODE"]["value"] == "verify-full"
    assert env["PGPASSWORD"]["valueFrom"]["secretKeyRef"]["name"] == "cvat-postgres-secret"
    assert "identity" not in json.dumps(pod).lower()


def test_manifest_persists_command_logs_without_kubernetes_credentials():
    """Retain failure output, the original backup command, and the token policy.

    The Job deadline holds every attempt. Each attempt gets an equal part of it, less 10
    minutes for Pod start and the failure-log upload.
    """
    root = Path(__file__).resolve().parents[4]
    job = yaml.safe_load((root / "storage/k8s/cvat-coordinated-backup.yaml").read_text())
    template = job["spec"]["jobTemplate"]["spec"]
    pod = template["template"]["spec"]
    container = pod["containers"][0]
    command = container["command"]
    attempts = template["backoffLimit"] + 1
    process_timeout = str(template["activeDeadlineSeconds"] // attempts - 600)
    assert process_timeout == "3000"
    assert command[:5] == [
        "python3",
        "-u",
        "-m",
        "k8s.failure_logging.run_with_python_failure_logging",
        "--",
    ]
    assert command[5:] == [
        "timeout",
        "-s",
        "INT",
        "-k",
        "15",
        process_timeout,
        "python3",
        "-u",
        "-m",
        "storage.recovery.protection.cvat_coordinated_backup",
    ]
    env = {item["name"]: item for item in container["env"]}
    assert env["PERSIST_COMMAND_LOGS_ONLY"]["value"] == "1"
    assert env["SEND_FAILURE_ALERTS"]["value"] == "0"
    assert env["POD_NAME"]["valueFrom"]["fieldRef"]["fieldPath"] == "metadata.name"
    assert env["POD_NAMESPACE"]["valueFrom"]["fieldRef"]["fieldPath"] == "metadata.namespace"
    assert pod["automountServiceAccountToken"] is False
