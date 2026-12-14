"""Read a published mirror receipt back from the destination alone."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess

import pytest

from storage.recovery.mirror import shared_media_destination as dest
from storage.recovery.mirror import shared_media_mirror as mirror
from tests.support.shared_media_test_support import (
    copy as copy,
    real_rclone as real_rclone,
    source as source,
)


def test_corrupt_destination_fails_independent_readback(source, tmp_path):
    """Fail the readback when a destination file differs from its receipt."""
    destination = tmp_path / "east"
    result = copy(source, destination)
    (destination / "IHV/SORTED/image.dat").write_bytes(b"corrupted")
    with pytest.raises((ValueError, RuntimeError, subprocess.CalledProcessError)):
        mirror.verify_media(destination, expected_receipt_sha256=result["receipt_sha256"])


def test_readback_rejects_tampered_or_unsafe_receipt(source, tmp_path):
    """Reject a changed receipt, such as one that adds a path outside the destination."""
    destination = tmp_path / "east"
    result = copy(source, destination)
    path = destination / result["receipt"]
    receipt = json.loads(path.read_text())
    receipt["files"]["../outside"] = {"size": 0, "sha256": "0" * 64}
    path.write_text(json.dumps(receipt))
    with pytest.raises(ValueError):
        mirror.verify_media(destination, expected_receipt_sha256=result["receipt_sha256"])


def test_readback_checks_receipt_paths_once_before_checksum(source, tmp_path, monkeypatch):
    """Look up each receipt file and directory path exactly once in a readback."""
    destination = tmp_path / "east"
    result = copy(source, destination)
    receipt = json.loads((destination / result["receipt"]).read_text())
    lookups = {
        str(destination / name): 0 for name in (*receipt["files"], *receipt["directories"])
    }

    def count_lookup(operation):
        def counted(path, *args, **kwargs):
            if isinstance(path, (str, os.PathLike)) and os.fspath(path) in lookups:
                lookups[os.fspath(path)] += 1
            return operation(path, *args, **kwargs)

        return counted

    monkeypatch.setattr(os, "stat", count_lookup(os.stat))
    monkeypatch.setattr(os, "lstat", count_lookup(os.lstat))

    assert mirror.verify_media(destination)["verified_files"] == result["files"]
    assert set(lookups.values()) == {1}


def test_readback_rejects_fifo_before_checksum(source, tmp_path, monkeypatch):
    """Reject a FIFO at a receipt file path before the readback starts rclone."""
    destination = tmp_path / "east"
    result = copy(source, destination)
    fifo = destination / "IHV_UPLOAD/zero"
    fifo.unlink()
    os.mkfifo(fifo)

    def unexpected_checksum(*args, **kwargs):
        pytest.fail("The readback must reject the FIFO before starting rclone.")

    monkeypatch.setattr(dest, "run_rclone", unexpected_checksum)
    with pytest.raises(ValueError, match="The destination file identity differs"):
        mirror.verify_media(destination, expected_receipt_sha256=result["receipt_sha256"])


def test_readback_rejects_changed_staged_paths(source, tmp_path, monkeypatch):
    """A matching comparison report cannot authorize paths outside the receipt."""
    destination = tmp_path / "east"
    (source / "IHV_UPLOAD/café.txt").write_bytes(b"cafe")
    result = copy(source, destination)
    assert mirror.verify_media(destination)["verified_files"] == result["files"]

    def change_staged_paths(command, *, lock_fd):
        assert command[:2] == ["checksum", "SHA256"]
        assert lock_fd >= 0
        hashes = Path(command[2])
        lines = hashes.read_text().splitlines()
        lines[0] = lines[0][:66] + "IHV_UPLOAD/another-file"
        hashes.write_text("\n".join(lines) + "\n")
        report = Path(command[command.index("--combined") + 1])
        report.write_text("".join("= " + line[66:] + "\n" for line in lines))

    monkeypatch.setattr(dest, "run_rclone", change_staged_paths)
    with pytest.raises(RuntimeError, match="The destination comparison is incomplete"):
        mirror.verify_media(destination, expected_receipt_sha256=result["receipt_sha256"])
