"""Hold the mirror lock and compare destination files with checksum lists."""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

from storage.recovery.mirror import shared_media_destination as dest
from storage.recovery.mirror import shared_media_mirror as mirror
from tests.support.shared_media_test_support import (
    copy as copy,
    real_rclone as real_rclone,
    source as source,
)


def test_lock_rejects_second_writer_and_survives_inherited_child(tmp_path):
    """Refuse a second writer while the lock or a child that inherited it is alive."""
    destination = tmp_path / "east"
    with dest.destination_lock(destination, shared=False) as lock:
        with pytest.raises(BlockingIOError):
            with dest.destination_lock(destination, shared=False):
                pass
        child = subprocess.Popen(
            [sys.executable, "-c", "import time;time.sleep(1)"], pass_fds=(lock.fileno(),)
        )
    try:
        with pytest.raises(BlockingIOError):
            with dest.destination_lock(destination, shared=False):
                pass
    finally:
        child.wait(timeout=5)
    with dest.destination_lock(destination, shared=False):
        pass


def test_batch_comparison_opens_only_batch_directories(source, tmp_path, monkeypatch):
    """A batch comparison must not walk the whole East tree. Each directory costs a round trip.

    The test blocks a retained directory outside the batch during the comparison. A walk of
    the tree then fails the run.
    """
    destination = tmp_path / "east"
    retained = destination / "IHV/retained-only"
    retained.mkdir(parents=True)
    (retained / "old.txt").write_bytes(b"retained")
    original = dest.run_rclone
    comparisons = 0

    def compare_while_blocked(command, *, lock_fd):
        nonlocal comparisons
        if command[0] != "checksum":
            return original(command, lock_fd=lock_fd)
        comparisons += 1
        retained.chmod(0)
        try:
            with pytest.raises(PermissionError):
                os.listdir(retained)
            return original(command, lock_fd=lock_fd)
        finally:
            retained.chmod(0o755)

    monkeypatch.setattr(dest, "run_rclone", compare_while_blocked)
    assert copy(source, destination)["files"] == 5
    assert comparisons == 1
    assert (retained / "old.txt").read_bytes() == b"retained"


def test_writer_comparison_reads_more_files_at_once_than_the_readback(
    source, tmp_path, monkeypatch
):
    """The West writer compares East files with 32 checkers. The East readback keeps 8.

    On December 5, 32 checkers read East from the writer node 1.4 to 2 times faster than 8.
    """
    destination = tmp_path / "east"
    original = dest.run_rclone
    checkers = []

    def record(command, *, lock_fd):
        if command[0] == "checksum":
            checkers.append(command[command.index("--checkers") + 1])
        return original(command, lock_fd=lock_fd)

    monkeypatch.setattr(dest, "run_rclone", record)
    copy(source, destination)
    mirror.verify_media(destination)
    assert checkers == ["32", "8"]
