"""Require a verified durable archive before a queue acknowledgement is authorized."""

from __future__ import annotations

import base64
import gzip
import hashlib
import io
import json
from pathlib import Path

import pytest

from k8s.waggle.waggle_queue_archive import archive_stream, store_batch


def batch(index: int = 1, count: int = 2) -> dict:
    records = []
    for i in range(count):
        body = f"original-payload-{i}".encode()
        records.append(
            {
                "exchange": "data.topic",
                "routing_key": "temperature",
                "body_b64": base64.b64encode(body).decode(),
                "body_sha256": hashlib.sha256(body).hexdigest(),
                "properties_b64": "",
                "redelivered_at_capture": False,
            }
        )
    raw = b"\n".join(json.dumps(x, sort_keys=True).encode() for x in records) + b"\n"
    data = gzip.compress(raw, mtime=0)
    return {
        "type": "batch",
        "index": index,
        "count": count,
        "sha256": hashlib.sha256(data).hexdigest(),
        "data": base64.b64encode(data).decode(),
    }


def test_archive_keeps_original_payloads_and_returns_verified_receipt(tmp_path: Path):
    """Store the batch bytes unchanged in a private file and return a matching receipt."""
    request = batch()
    receipt = store_batch(tmp_path / "archive", request, expected_index=1)
    saved = Path(receipt["path"]).read_bytes()
    assert hashlib.sha256(saved).hexdigest() == request["sha256"]
    records = [json.loads(x) for x in gzip.decompress(saved).splitlines()]
    assert [base64.b64decode(x["body_b64"]) for x in records] == [
        b"original-payload-0",
        b"original-payload-1",
    ]
    assert receipt["count"] == 2
    assert Path(receipt["path"]).stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("field,value", [("sha256", "0" * 64), ("count", 3), ("index", 2)])
def test_invalid_batch_cannot_authorize_ack(tmp_path: Path, field: str, value):
    """Send no ack permit for a batch with a wrong digest, count, or index."""
    request = batch()
    request[field] = value
    outgoing = io.StringIO()
    incoming = io.StringIO(json.dumps(request) + "\n")
    with pytest.raises((ValueError, OSError)):
        archive_stream(incoming, outgoing, tmp_path / "archive", max_bytes=1024**2)
    assert outgoing.getvalue() == ""


def test_corrupt_body_digest_cannot_authorize_ack(tmp_path: Path):
    """Reject a batch in which any record body does not match its digest."""
    request = batch()
    records = [
        json.loads(x) for x in gzip.decompress(base64.b64decode(request["data"])).splitlines()
    ]
    records[0]["body_sha256"] = "0" * 64
    data = gzip.compress(b"\n".join(json.dumps(x).encode() for x in records) + b"\n")
    request.update(
        data=base64.b64encode(data).decode(), sha256=hashlib.sha256(data).hexdigest()
    )
    with pytest.raises(ValueError):
        store_batch(tmp_path / "archive", request, expected_index=1)


def test_archive_does_not_overwrite_an_existing_batch(tmp_path: Path):
    """Refuse to write over an archived batch and keep its original bytes."""
    directory = tmp_path / "archive"
    request = batch()
    receipt = store_batch(directory, request, expected_index=1)
    original = Path(receipt["path"]).read_bytes()
    with pytest.raises(FileExistsError):
        store_batch(directory, request, expected_index=1)
    assert Path(receipt["path"]).read_bytes() == original


def test_successful_stream_authorizes_only_verified_batch(tmp_path: Path):
    """Send one ack permit, for the stored batch and its digest, then finish the stream."""
    request = batch()
    incoming = io.StringIO(
        "\n".join(
            json.dumps(x)
            for x in [
                request,
                {"type": "acked", "index": 1, "count": 2},
                {"type": "done", "records": 2},
            ]
        )
        + "\n"
    )
    outgoing = io.StringIO()
    result = archive_stream(incoming, outgoing, tmp_path / "archive", max_bytes=1024**2)
    assert result["records"] == 2
    assert [json.loads(x) for x in outgoing.getvalue().splitlines()] == [
        {"ack_index": 1, "sha256": request["sha256"]}
    ]


def test_fsync_failure_never_authorizes_source_deletion(tmp_path: Path, monkeypatch):
    """Send no ack permit when the archive cannot sync the batch to disk."""
    import os

    def unavailable(_fd):
        raise OSError("synthetic storage failure")

    monkeypatch.setattr(os, "fsync", unavailable)
    outgoing = io.StringIO()
    with pytest.raises(OSError):
        archive_stream(
            io.StringIO(json.dumps(batch()) + "\n"),
            outgoing,
            tmp_path / "archive",
            max_bytes=1024**2,
        )
    assert outgoing.getvalue() == ""


def test_disconnect_after_archive_retains_durable_copy(tmp_path: Path):
    """Keep the stored batch when the stream ends before the ack confirmation."""
    request = batch()
    directory = tmp_path / "archive"
    with pytest.raises(ValueError, match="confirmation|ended"):
        archive_stream(
            io.StringIO(json.dumps(request) + "\n"),
            io.StringIO(),
            directory,
            max_bytes=1024**2,
        )
    files = list(directory.glob("*.jsonl.gz"))
    assert len(files) == 1
    assert hashlib.sha256(files[0].read_bytes()).hexdigest() == request["sha256"]


def test_byte_limit_is_checked_before_ack(tmp_path: Path):
    """Reject a stream over its byte limit before any ack permit."""
    outgoing = io.StringIO()
    with pytest.raises(ValueError):
        archive_stream(
            io.StringIO(json.dumps(batch()) + "\n"),
            outgoing,
            tmp_path / "archive",
            max_bytes=1,
        )
    assert outgoing.getvalue() == ""


@pytest.mark.parametrize("mode", ["durable", "bad-permit", "storage-failure", "no-permit"])
def test_agent_deletes_only_after_a_matching_durable_permit(tmp_path: Path, monkeypatch, mode):
    """Ack queue messages only after a permit whose digest matches a stored batch."""
    from types import SimpleNamespace
    import pika
    from k8s.waggle.waggle_queue_archive_agent import run_agent

    class Channel:
        def __init__(self):
            self.remaining = [b"first original body", b"second original body"]
            self.acked = []

        def basic_qos(self, **_kwargs):
            pass

        def queue_declare(self, **_kwargs):
            return SimpleNamespace(method=SimpleNamespace(consumer_count=0))

        def basic_get(self, _queue, *, auto_ack):
            assert not auto_ack
            body = self.remaining.pop(0)
            return (
                SimpleNamespace(
                    exchange="data.topic",
                    routing_key="temperature",
                    redelivered=False,
                    delivery_tag=2 - len(self.remaining),
                ),
                pika.BasicProperties(headers={"binary": b"header"}),
                body,
            )

        def basic_ack(self, *, delivery_tag, multiple):
            assert len(list((tmp_path / "archive").glob("*.jsonl.gz"))) == 1
            self.acked.append((delivery_tag, multiple))

    class Connection:
        def __init__(self):
            self.is_open = True
            self.ch = Channel()

        def channel(self):
            return self.ch

        def close(self):
            self.is_open = False

    conn = Connection()
    monkeypatch.setattr(pika, "BlockingConnection", lambda *_args: conn)
    incoming = io.StringIO("")

    class Outgoing:
        def write(self, line):
            frame = json.loads(line)
            if frame["type"] != "batch":
                return
            if mode == "storage-failure":
                raise OSError("synthetic archive disk failure")
            if mode == "no-permit":
                return
            receipt = store_batch(tmp_path / "archive", frame, expected_index=1)
            digest = receipt["sha256"] if mode == "durable" else "0" * 64
            incoming.write(json.dumps({"ack_index": 1, "sha256": digest}) + "\n")
            incoming.seek(0)

        def flush(self):
            pass

    config = {
        "host": "synthetic",
        "port": 5672,
        "username": "synthetic",
        "password": "synthetic",
        "queue": "synthetic",
        "limit": 2,
    }
    if mode == "durable":
        run_agent(config, incoming, Outgoing())
        assert conn.ch.acked == [(2, True)]
    else:
        with pytest.raises((ValueError, OSError)):
            run_agent(config, incoming, Outgoing())
        assert conn.ch.acked == []
    assert not conn.is_open


def test_new_directory_links_are_synced_before_ack(tmp_path: Path, monkeypatch):
    """Sync each new archive directory and its parents before the ack permit goes out."""
    import os
    import stat

    synced = set()
    original = os.fsync

    def observe(fd):
        info = os.fstat(fd)
        if stat.S_ISDIR(info.st_mode):
            synced.add((info.st_dev, info.st_ino))
        original(fd)

    monkeypatch.setattr(os, "fsync", observe)
    directory = tmp_path / "new-parent" / "new-child" / "archive"
    request = batch()
    incoming = io.StringIO(
        "\n".join(
            json.dumps(x)
            for x in [
                request,
                {"type": "acked", "index": 1, "count": 2},
                {"type": "done", "records": 2},
            ]
        )
        + "\n"
    )

    class Permit(io.StringIO):
        def write(self, value):
            for path in [directory, *directory.parents]:
                info = path.stat()
                assert (info.st_dev, info.st_ino) in synced
            return super().write(value)

    archive_stream(incoming, Permit(), directory, max_bytes=1024**2)
