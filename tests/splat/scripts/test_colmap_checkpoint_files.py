"""Verify the bundle adjustment file handoffs used by the COLMAP runner."""

from contextlib import closing
import errno
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from types import SimpleNamespace

import pytest

from splat.scripts import colmap_checkpoint_files
from splat.scripts.colmap_checkpoint_files import copy_verified, rename_new_path, snapshot


TABLES = ("images", "keypoints", "descriptors", "two_view_geometries")


@pytest.mark.parametrize("machine, number", [("x86_64", 316), ("aarch64", 276)])
def test_linux_rename_uses_kernel_when_libc_has_no_wrapper(
    tmp_path, monkeypatch, machine, number
):
    """Call the renameat2 syscall by number with no-replace when libc lacks a wrapper."""
    source, destination = tmp_path / "stage", tmp_path / "output"
    calls = []

    def syscall(syscall_number, old_dir, old_path, new_dir, new_path, flags):
        calls.append((syscall_number.value, old_dir, old_path, new_dir, new_path, flags))
        return 0

    with monkeypatch.context() as injection:
        injection.setattr(colmap_checkpoint_files.sys, "platform", "linux")
        injection.setattr(
            colmap_checkpoint_files.os, "uname", lambda: SimpleNamespace(machine=machine)
        )
        injection.setattr(
            colmap_checkpoint_files, "CDLL", lambda *a, **k: SimpleNamespace(syscall=syscall)
        )
        rename_new_path(source, destination)

    assert calls == [(number, -100, os.fsencode(source), -100, os.fsencode(destination), 1)]


@pytest.mark.parametrize("kind", ["file", "directory"])
def test_rename_claims_the_name_where_the_filesystem_rejects_no_replace(
    tmp_path, monkeypatch, kind
):
    """Publish at an unused path where renameat2 gives EINVAL, as on the CephFS kernel client.

    On December 21 the mapping handoff failed on CephFS, because that client rejects every
    rename flag. A used name must still stay unchanged.
    """

    def staged(name: str) -> Path:
        path = tmp_path / name
        if kind == "file":
            path.write_text(name)
        else:
            path.mkdir()
            (path / "model.bin").write_text(name)
        return path

    def content(path: Path) -> str:
        return (path if kind == "file" else path / "model.bin").read_text()

    used = staged("used")
    with monkeypatch.context() as injection:
        injection.setattr(colmap_checkpoint_files.sys, "platform", "linux")
        injection.setattr(
            colmap_checkpoint_files,
            "CDLL",
            lambda *a, **k: SimpleNamespace(renameat2=lambda *args: -1),
        )
        injection.setattr(colmap_checkpoint_files, "get_errno", lambda: errno.EINVAL)
        first = staged("first")
        rename_new_path(first, tmp_path / "published")
        second = staged("second")
        with pytest.raises(FileExistsError):
            rename_new_path(second, used)

    assert not first.exists()
    assert content(tmp_path / "published") == "first"
    assert content(used) == "used"
    assert content(second) == "second"


def write_features(database: sqlite3.Connection) -> None:
    for table in TABLES:
        database.execute(f"CREATE TABLE {table} (value INTEGER)")
        database.execute(f"INSERT INTO {table} VALUES (1)")
    database.commit()


def test_snapshot_uses_committed_wal_rows(tmp_path):
    """Snapshot only committed WAL rows and leave the writer's open transaction intact."""
    source, destination = tmp_path / "source.db", tmp_path / "checkpoints" / "snapshot.db"
    with closing(sqlite3.connect(source)) as writer:
        assert writer.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
        write_features(writer)
        writer.execute("INSERT INTO images VALUES (2)")
        assert snapshot(source, destination) == dict.fromkeys(TABLES, 1)
        assert writer.execute("SELECT value FROM images ORDER BY value").fetchall() == [
            (1,),
            (2,),
        ]

    with closing(sqlite3.connect(destination)) as reader:
        assert reader.execute("SELECT value FROM images").fetchall() == [(1,)]


def test_snapshot_rejects_incomplete_features_without_publishing(tmp_path):
    """Reject a database with unequal feature rows and leave no snapshot or scratch file."""
    source, destination = tmp_path / "source.db", tmp_path / "incomplete.db"
    with closing(sqlite3.connect(source)) as writer, writer:
        write_features(writer)
        writer.execute("DELETE FROM descriptors")

    with pytest.raises(ValueError, match="feature rows"):
        snapshot(source, destination)
    assert not destination.exists()
    assert sorted(path.name for path in tmp_path.iterdir()) == ["source.db"]


@pytest.mark.parametrize("source_alias", [None, "alias.db", "alias.bin"])
def test_copy_rejects_database_with_uncheckpointed_source_wal(tmp_path, source_alias):
    """Refuse to copy a database, or a link to one, while its source WAL file exists."""
    source, destination = tmp_path / "source.db", tmp_path / "destination.db"
    with closing(sqlite3.connect(source)) as writer:
        assert writer.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
        write_features(writer)
        if source_alias:
            alias = tmp_path / source_alias
            alias.symlink_to(source)
            source = alias
        with pytest.raises(FileExistsError, match="source.db-wal"):
            copy_verified(source, destination)
    assert not destination.exists()


@pytest.mark.parametrize("suffix", ["-wal", "-shm", "-journal"])
def test_database_destination_sidecar_prevents_publication(tmp_path, suffix):
    """Publish no database while a WAL, SHM, or journal file sits beside the destination."""
    source, destination = tmp_path / "source.db", tmp_path / "destination.db"
    with closing(sqlite3.connect(source)) as writer:
        write_features(writer)
    sidecar = destination.with_name(destination.name + suffix)
    sidecar.write_bytes(b"existing journal")

    for publish in (snapshot, copy_verified):
        with pytest.raises(FileExistsError):
            publish(source, destination)
        assert sidecar.read_bytes() == b"existing journal"
        assert not destination.exists()


def test_failed_copy_preserves_previous_destination_and_other_scratch_file(tmp_path):
    """Keep the previous destination and other files when a copy fails its hash check."""
    source, destination = tmp_path / "source.bin", tmp_path / "cameras.bin"
    source.write_bytes(b"new")
    destination.write_bytes(b"previous")
    other = destination.with_suffix(".bin.partial")
    other.write_bytes(b"other owner")

    with pytest.raises(ValueError, match="SHA-256"):
        copy_verified(source, destination, "0" * 64)
    assert destination.read_bytes() == b"previous"
    assert other.read_bytes() == b"other owner"
    assert set(tmp_path.iterdir()) == {source, destination, other}


def test_stage_cli_preserves_archive_receipt_and_file_bytes(tmp_path):
    """Make the stage command copy exact bytes and print the archived receipt fields."""
    source, destination = tmp_path / "source.bin", tmp_path / "staged" / "points3D.bin"
    payload = bytes(range(256)) * 35_000 + b"last bytes"
    source.write_bytes(payload)
    checksum = sha256(payload).hexdigest()
    command = [sys.executable, "-m", "splat.scripts.colmap_checkpoint_files", "stage"]
    result = subprocess.check_output(
        [*command, str(source), str(destination), "--expected", checksum],
        text=True,
        timeout=15,
    )
    receipt = json.loads(result)
    assert receipt.pop("elapsed_seconds") >= 0
    assert receipt == {"sha256": checksum, "bytes": len(payload), "command": "stage"}
    assert destination.read_bytes() == source.read_bytes() == payload


@pytest.mark.parametrize("release_cache", ["0", "1"])
def test_publish_cli_preserves_page_cache_receipt_control(tmp_path, release_cache):
    """Add the page cache release result to the publish receipt only when it is enabled."""
    source, destination = tmp_path / "source.bin", tmp_path / "published.bin"
    source.write_bytes(b"checkpoint")
    command = [sys.executable, "-m", "splat.scripts.colmap_checkpoint_files", "publish"]
    receipt = json.loads(
        subprocess.check_output(
            [*command, str(source), str(destination)],
            text=True,
            timeout=10,
            env={**os.environ, "CHECKPOINT_RELEASE_PAGE_CACHE": release_cache},
        )
    )
    assert receipt["sha256"] == sha256(b"checkpoint").hexdigest()
    assert destination.read_bytes() == b"checkpoint"
    if release_cache == "0":
        assert "page_cache" not in receipt
    else:
        cache = receipt["page_cache"]
        assert cache["supported"] == hasattr(os, "posix_fadvise")
        outcomes = set(cache["released"]) | set(cache["errors"])
        assert outcomes == ({str(source), str(destination)} if cache["supported"] else set())
