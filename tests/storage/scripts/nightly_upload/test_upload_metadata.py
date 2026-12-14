"""Exercise metadata selection against remote changes and real rclone transfers."""

from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import subprocess

import pytest

from storage.scripts.nightly_upload.upload_metadata import main, select_uploads, timestamp_ns


class Remote:
    def __init__(self):
        self.objects = {}
        self.calls = []

    def get_paginator(self, name):
        assert name == "list_objects_v2"
        return self

    def paginate(self, **kwargs):
        return [{"Contents": list(self.objects.values())}]

    def head_object(self, **kwargs):
        self.calls.append(kwargs["Key"])
        row = self.objects[kwargs["Key"]]
        assert kwargs["IfMatch"] == row["ETag"]
        return {
            "ContentLength": row["Size"],
            **row,
            "LastModified": row["LastModified"].replace(microsecond=0),
        }

    def add(self, name, stamp="10.123456789", *, size=4, etag="one"):
        self.objects[name] = dict(
            Key=name,
            Size=size,
            ETag=etag,
            LastModified=datetime(2026, 9, 12, microsecond=123000, tzinfo=timezone.utc),
            Metadata={} if stamp is None else {"mtime": stamp},
        )


def source(name, stamp="1970-01-01T00:00:10.123456789Z", size=4):
    return dict(Path=name, Size=size, ModTime=stamp)


def test_selection_and_cache_invalidation():
    """Select changed or unknown files, and send HEAD again when the S3 identity changes."""
    remote = Remote()
    for name in ("same", "changed-time", "changed-size", "no-time"):
        remote.add(name)
    remote.add("no-time", None)
    remote.add("changed-size", size=5)
    rows = [
        source("same"),
        source("changed-time", "1970-01-01T00:00:09Z"),
        source("changed-size"),
        source("no-time"),
        source("new"),
    ]
    with closing(sqlite3.connect(":memory:")) as cache:
        selected = select_uploads(rows, remote, "bucket", "", cache)
        assert {r["Path"] for r in selected} == {
            "changed-time",
            "changed-size",
            "no-time",
            "new",
        }
        assert len(remote.calls) == 3
        assert select_uploads(rows, remote, "bucket", "", cache) == selected
        assert len(remote.calls) == 3
        remote.add("same", "20", etag="replacement")
        assert len(select_uploads(rows, remote, "bucket", "", cache)) == 5
        assert len(remote.calls) == 4
        # Same ETag but changed server time must also invalidate cached metadata.
        remote.objects["same"]["LastModified"] = datetime(2026, 9, 13, tzinfo=timezone.utc)
        select_uploads(rows, remote, "bucket", "", cache)
        assert len(remote.calls) == 5
        del remote.objects["same"]
        assert len(select_uploads(rows, remote, "bucket", "", cache)) == 5


def test_head_failure_aborts_selection():
    """Stop the selection on a failed HEAD request after a bounded number of requests."""
    remote = Remote()
    rows = [source(str(number)) for number in range(100)]
    for row in rows:
        remote.add(row["Path"])

    def fail(**kwargs):
        remote.calls.append(kwargs["Key"])
        raise RuntimeError("request failed")

    remote.head_object = fail
    with (
        closing(sqlite3.connect(":memory:")) as cache,
        pytest.raises(RuntimeError, match="request failed"),
    ):
        select_uploads(rows, remote, "bucket", "", cache, workers=2)
    assert 1 <= len(remote.calls) <= 8


@pytest.mark.parametrize("name", ["../bad", "/absolute", "line\nbreak", "line\rbreak"])
def test_unsafe_paths_fail_before_requests(name):
    """Reject an escaping, absolute, or line-break path before any S3 request."""
    remote = Remote()
    with closing(sqlite3.connect(":memory:")) as cache, pytest.raises(ValueError):
        select_uploads([source(name)], remote, "bucket", "", cache)
    assert remote.calls == []


def test_fractional_timestamp_and_offsets():
    """Parse nanosecond timestamps with UTC offsets, and give None for bad text."""
    assert timestamp_ns("1970-01-01T01:00:10.123456789+01:00") == 10123456789
    assert timestamp_ns("1970-01-01T00:00:10Z") == 10000000000
    assert timestamp_ns("bad") is None


def test_real_selected_transfer_keeps_integrity_checks(tmp_path: Path, monkeypatch):
    """Copy only the selected files, and keep the rclone checksum checks on."""
    import os
    import shutil

    rclone = shutil.which("rclone")
    if rclone is None:
        pytest.skip("rclone is required for the local transfer integration test")
    src = tmp_path / "source"
    dst = tmp_path / "destination"
    src.mkdir()
    dst.mkdir()
    for name in ("changed", "unchanged", "silent"):
        (src / name).write_text("good")
        (dst / name).write_text("evil" if name == "silent" else "good")
        os.utime(src / name, ns=(10000000000, 10000000000))
        os.utime(dst / name, ns=(10000000000, 10000000000))
    (src / "changed").write_text("edit")
    os.utime(src / "changed", ns=(20000000000, 20000000000))
    rows = json.loads(subprocess.check_output([rclone, "lsjson", str(src), "--files-only"]))
    remote = Remote()
    for name in ("changed", "unchanged", "silent"):
        remote.add(name, "10")
    with closing(sqlite3.connect(":memory:")) as cache:
        selected = select_uploads(rows, remote, "bucket", "", cache)
    assert [r["Path"] for r in selected] == ["changed"]
    import boto3
    import sys

    real_run = subprocess.run
    commands = []

    def redirect_s3(command, *args, **kwargs):
        command = list(command)
        if command[1:2] == ["copy"]:
            assert command[3] == ":s3:bucket"
            commands.append(command.copy())
            command[3] = str(dst)
        return real_run(command, *args, **kwargs)

    monkeypatch.setattr(boto3, "client", lambda *args, **kwargs: remote)
    monkeypatch.setattr(subprocess, "run", redirect_s3)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "upload_metadata",
            "--cache-dir",
            str(tmp_path / "cache"),
            "--baseline-dir",
            str(tmp_path / "baselines"),
            str(src),
            ":s3:bucket",
        ],
    )
    main()
    assert len(commands) == 1
    assert "--ignore-checksum" not in commands[0]
    assert "--s3-disable-checksum" not in commands[0]
    assert (dst / "changed").read_text() == "edit"
    assert (dst / "silent").read_text() == "evil"
    audit = subprocess.run(
        [rclone, "check", str(src), str(dst), "--download", "--one-way"],
        capture_output=True,
        text=True,
    )
    assert audit.returncode != 0
    assert "silent" in audit.stderr


def test_legacy_baseline_preserves_future_change_detection():
    """Record a legacy baseline once, and still select later local edits or S3 changes."""
    remote = Remote()
    remote.add("legacy", None)
    remote.add("known")
    remote.add("older-time", "9")
    remote.add("different-size", None, size=5)
    rows = [
        source("legacy"),
        source("known"),
        source("different-size"),
        source("new"),
        source("older-time"),
    ]
    with (
        closing(sqlite3.connect(":memory:")) as cache,
        closing(sqlite3.connect(":memory:")) as baseline,
    ):
        planned = select_uploads(
            rows, remote, "bucket", "", cache, baseline=baseline, establish_baseline=True
        )
        assert {row["Path"] for row in planned} == {"different-size", "new"}
        assert baseline.execute("SELECT path FROM baseline ORDER BY path").fetchall() == [
            ("legacy",),
            ("older-time",),
        ]
        cache.execute("DELETE FROM metadata")
        assert select_uploads(rows, remote, "bucket", "", cache, baseline=baseline) == planned
        # Re-running baseline creation cannot conceal subsequent edits.
        rows[0] = source("legacy", "1970-01-01T00:00:20Z")
        assert (
            len(
                select_uploads(
                    rows,
                    remote,
                    "bucket",
                    "",
                    cache,
                    baseline=baseline,
                    establish_baseline=True,
                )
            )
            == 3
        )
        rows[0] = source("legacy", size=6)
        assert len(select_uploads(rows, remote, "bucket", "", cache, baseline=baseline)) == 3
        rows[0] = source("legacy")
        remote.add("legacy", None, etag="replaced")
        assert (
            len(
                select_uploads(
                    rows,
                    remote,
                    "bucket",
                    "",
                    cache,
                    baseline=baseline,
                    establish_baseline=True,
                )
            )
            == 3
        )
        remote.add("later-legacy", None)
        rows.append(source("later-legacy"))
        assert len(select_uploads(rows, remote, "bucket", "", cache, baseline=baseline)) == 4
        rows[4] = source("older-time", "1970-01-01T00:00:09Z")
        assert len(select_uploads(rows, remote, "bucket", "", cache, baseline=baseline)) == 5
        remote.add("older-time", "9", etag="uploaded-edit")
        assert len(select_uploads(rows, remote, "bucket", "", cache, baseline=baseline)) == 4


def test_baseline_creation_requires_plan_only(monkeypatch):
    """Reject ``--establish-legacy-baseline`` without ``--plan-only``."""
    import sys

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "upload_metadata",
            "--cache-dir",
            "/unused",
            "--establish-legacy-baseline",
            "/source",
            ":s3:bucket",
        ],
    )
    with pytest.raises(SystemExit) as result:
        main()
    assert result.value.code == 2
