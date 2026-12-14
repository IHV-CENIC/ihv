"""Copy shared media, prove each file, and publish a receipt only for a complete cohort."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from threading import Barrier

import pytest

from storage.recovery.mirror import shared_media_destination as dest
from storage.recovery.mirror import shared_media_mirror as mirror
from storage.recovery.mirror import shared_media_writer as writer
from tests.support.shared_media_test_support import (
    copy as copy,
    real_rclone as real_rclone,
    source as source,
)


def test_complete_copy_independent_readback_and_retained_versions(source, tmp_path):
    """Copy every file, keep replaced and removed ones, and verify without the source."""
    destination = tmp_path / "east"
    first = copy(source, destination)
    assert first["files"] == 5 and first["bytes"] == sum(
        p.stat().st_size for p in source.rglob("*") if p.is_file()
    )
    assert (destination / "IHV/SORTED/empty").is_dir()
    changed = source / "IHV/SORTED/image.dat"
    changed.write_bytes(b"image replacement")
    removed = source / "IHV_UPLOAD/# retained.txt"
    removed.unlink()
    second = copy(source, destination)
    assert second["files"] == 4
    assert (destination / "IHV_UPLOAD/# retained.txt").read_bytes() == b"hash name"
    assert any(
        p.read_bytes() == b"image original"
        for p in (destination / ".ihv-mirror/versions").rglob("image.dat")
    )
    shutil.rmtree(source)
    assert (
        mirror.verify_media(destination, expected_receipt_sha256=second["receipt_sha256"])[
            "verified_files"
        ]
        == 4
    )
    receipt = json.loads((destination / second["receipt"]).read_text())
    assert (
        receipt["files"]["IHV/SORTED/image.dat"]["sha256"]
        == hashlib.sha256(b"image replacement").hexdigest()
    )


def test_copy_failure_preserves_previous_success(source, tmp_path, monkeypatch):
    """Keep the previous success pointer when a later copy fails."""
    destination = tmp_path / "east"
    copy(source, destination)
    pointer = (destination / ".ihv-mirror/latest-success.json").read_bytes()
    original = dest.run_rclone

    def fail(command, **kwargs):
        if command[0] == "copy":
            raise subprocess.CalledProcessError(7, command)
        return original(command, **kwargs)

    monkeypatch.setattr(dest, "run_rclone", fail)
    with pytest.raises(subprocess.CalledProcessError):
        copy(source, destination)
    assert (destination / ".ihv-mirror/latest-success.json").read_bytes() == pointer


def test_changed_source_never_publishes_success(source, tmp_path, monkeypatch):
    """Publish no success pointer while the source changes on every attempt."""
    destination = tmp_path / "east"
    original = dest.run_rclone

    def mutate(command, **kwargs):
        out = original(command, **kwargs)
        if command[0] == "hashsum":
            (source / "IHV/SORTED/image.dat").write_bytes(b"changed during receipt")
        return out

    monkeypatch.setattr(dest, "run_rclone", mutate)
    with pytest.raises(RuntimeError, match="Source changed"):
        copy(source, destination)
    assert not (destination / ".ihv-mirror/latest-success.json").exists()


@pytest.mark.parametrize(
    "stage, when", [("hashsum", "before"), ("hashsum", "after"), ("checksum", "after")]
)
def test_finite_source_changes_reverify_only_changed_files(
    source, tmp_path, monkeypatch, stage, when
):
    """After a source change, hash again only changed or added files, and keep old ones."""
    destination = tmp_path / "east"
    changed = "IHV/SORTED/image.dat"
    removed = "IHV_UPLOAD/# retained.txt"
    added = "IHV_UPLOAD/new/new.dat"
    originals = {
        path.relative_to(source).as_posix() for path in source.rglob("*") if path.is_file()
    }
    checked = []
    changed_source = False
    original = dest.run_rclone

    def move_source():
        nonlocal changed_source
        changed_source = True
        (source / changed).write_bytes(b"refreshed overnight")
        (source / removed).unlink()
        (source / added).parent.mkdir()
        (source / added).write_bytes(b"new capture")

    def refresh(command, **kwargs):
        if command[0] == "hashsum":
            index = command.index("--files-from-raw") + 1
            checked.append(set(Path(command[index]).read_text().splitlines()))
        if not changed_source and command[0] == stage and when == "before":
            move_source()
        out = original(command, **kwargs)
        if not changed_source and command[0] == stage and when == "after":
            move_source()
        return out

    monkeypatch.setattr(dest, "run_rclone", refresh)
    result = copy(source, destination)

    assert checked == [originals, {changed, added}]
    assert (destination / changed).read_bytes() == b"refreshed overnight"
    assert (destination / added).read_bytes() == b"new capture"
    assert (destination / removed).read_bytes() == b"hash name"
    receipt = json.loads((destination / result["receipt"]).read_text())
    assert set(receipt["files"]) == (originals - {removed}) | {added}
    assert any(
        path.read_bytes() == b"image original"
        for path in (destination / ".ihv-mirror/versions").rglob("image.dat")
    )
    shutil.rmtree(source)
    assert mirror.verify_media(destination, expected_receipt_sha256=result["receipt_sha256"])[
        "verified_files"
    ] == len(originals)


def test_source_deletion_during_inventory_restarts_the_scan(source, tmp_path, monkeypatch):
    """Scan the source again when a file goes away mid-scan, and keep its copy."""
    destination = tmp_path / "east"
    removed = source / "IHV_UPLOAD/# retained.txt"
    lstat = Path.lstat
    rclone = dest.run_rclone
    copied = False
    removed_once = False

    def copy_then_enable_deletion(command, **kwargs):
        nonlocal copied
        result = rclone(command, **kwargs)
        if command[0] == "copy":
            copied = True
        return result

    def delete_before_inspection(path, *args, **kwargs):
        nonlocal removed_once
        if path == removed and copied and not removed_once:
            removed_once = True
            removed.unlink()
        return lstat(path, *args, **kwargs)

    monkeypatch.setattr(dest, "run_rclone", copy_then_enable_deletion)
    monkeypatch.setattr(Path, "lstat", delete_before_inspection)
    result = copy(source, destination)

    assert removed_once and result["files"] == 4
    assert (destination / "IHV_UPLOAD/# retained.txt").read_bytes() == b"hash name"
    assert mirror.verify_media(destination)["verified_files"] == 4


def test_source_change_during_repair_rechecks_new_bytes(source, tmp_path, monkeypatch):
    """Check the new source bytes when the source changes during a repair copy."""
    destination = tmp_path / "east"
    media = "IHV/SORTED/image.dat"
    original = dest.run_rclone
    repairs = []

    def refresh(command, **kwargs):
        if command[0] == "copy" and "--ignore-times" in command:
            repairs.append(command)
            (source / media).write_bytes(b"arrived during repair")
        out = original(command, **kwargs)
        if command[0] == "copy" and "--ignore-times" not in command:
            (destination / media).write_bytes(b"damaged destination")
        return out

    monkeypatch.setattr(dest, "run_rclone", refresh)
    result = copy(source, destination)

    assert len(repairs) == 1
    assert (destination / media).read_bytes() == b"arrived during repair"
    receipt = json.loads((destination / result["receipt"]).read_text())
    assert (
        receipt["files"][media]["sha256"]
        == hashlib.sha256(b"arrived during repair").hexdigest()
    )
    assert any(
        path.read_bytes() == b"damaged destination"
        for path in (destination / ".ihv-mirror/versions").rglob("image.dat")
    )


def test_failed_comparison_does_not_reuse_previous_round_report(source, tmp_path, monkeypatch):
    """Fail a run whose comparison fails, and never use the report of an earlier round."""
    destination = tmp_path / "east"
    first = "IHV/SORTED/image.dat"
    second = "IHV_UPLOAD/# retained.txt"
    original = dest.run_rclone
    comparisons = 0

    def change_then_fail(command, **kwargs):
        nonlocal comparisons
        if command[0] == "copy" and "--ignore-times" in command and comparisons == 1:
            (source / first).write_bytes(b"first file after refresh")
        if command[0] == "checksum":
            comparisons += 1
            if comparisons == 3:
                raise subprocess.CalledProcessError(5, command)
        try:
            result = original(command, **kwargs)
        finally:
            if command[0] == "checksum" and comparisons == 2:
                (source / second).write_bytes(b"second file after refresh")
        if command[0] == "copy" and "--ignore-times" not in command:
            (destination / first).write_bytes(b"incorrect first file")
            (destination / second).write_bytes(b"incorrect second file")
        return result

    monkeypatch.setattr(dest, "run_rclone", change_then_fail)
    with pytest.raises(RuntimeError, match="destination comparison is incomplete"):
        copy(source, destination)
    assert comparisons == 3
    assert not (destination / ".ihv-mirror/latest-success.json").exists()


@pytest.mark.parametrize("mode", ["removed", "unexplained", "fatal", "no-receipt"])
def test_hash_failure_reuses_only_fresh_output_with_explained_gaps(
    source, tmp_path, monkeypatch, mode
):
    """Reuse failed hash output only on a nonfatal exit, when fresh, with deleted-file gaps."""
    destination = tmp_path / "east"
    original = dest.run_rclone
    missing = "IHV_UPLOAD/# retained.txt"
    removed = source / missing
    interrupted = False

    def disappear(command, **kwargs):
        nonlocal interrupted
        if command[0] != "hashsum" or interrupted:
            return original(command, **kwargs)
        interrupted = True
        if mode != "unexplained":
            removed.unlink()
        if mode != "no-receipt":
            original(command, **kwargs)
        if mode == "unexplained":
            report = Path(command[command.index("--output-file") + 1])
            report.write_text(
                "".join(
                    line
                    for line in report.read_text().splitlines(keepends=True)
                    if not line.endswith("  " + missing + "\n")
                )
            )
        raise subprocess.CalledProcessError(7 if mode == "fatal" else 1, command)

    monkeypatch.setattr(dest, "run_rclone", disappear)
    if mode != "removed":
        with pytest.raises(subprocess.CalledProcessError):
            copy(source, destination)
        assert not (destination / ".ihv-mirror/latest-success.json").exists()
        return

    result = copy(source, destination)
    receipt = json.loads((destination / result["receipt"]).read_text())
    assert missing not in receipt["files"] and result["files"] == 4
    assert (destination / missing).read_bytes() == b"hash name"
    assert mirror.verify_media(destination)["verified_files"] == 4


@pytest.mark.parametrize(
    "stage, option, match",
    [
        ("hashsum", "--output-file", "receipt is incomplete"),
        ("checksum", "--combined", "comparison is incomplete"),
    ],
)
def test_missing_checksum_result_never_publishes_success(
    source, tmp_path, monkeypatch, stage, option, match
):
    """Publish no success when a hash or comparison report is missing a line."""
    destination = tmp_path / "east"
    original = dest.run_rclone

    def omit(command, **kwargs):
        out = original(command, **kwargs)
        if command[0] == stage:
            report = Path(command[command.index(option) + 1])
            report.write_text("".join(report.read_text().splitlines(keepends=True)[:-1]))
        return out

    monkeypatch.setattr(dest, "run_rclone", omit)
    with pytest.raises(RuntimeError, match=match):
        copy(source, destination)
    assert not (destination / ".ihv-mirror/latest-success.json").exists()


@pytest.mark.parametrize("kind", ["link", "newline", "fifo"])
def test_unsupported_entries_fail_before_destination_writes(source, tmp_path, kind):
    """Reject a source link, newline name, or FIFO before any destination write."""
    if kind == "link":
        (source / "link").symlink_to(source / "IHV")
    elif kind == "newline":
        (source / "line\nbreak").write_bytes(b"unsupported")
    else:
        os.mkfifo(source / "fifo")
    destination = tmp_path / "east"
    with pytest.raises(ValueError):
        copy(source, destination)
    assert not (destination / "IHV").exists()


@pytest.mark.parametrize("kind", ["file link", "directory link", "newline", "fifo"])
def test_the_destination_walk_rejects_unsafe_paths(source, tmp_path, monkeypatch, kind):
    """Reject unsupported entries in retained directories before starting a transfer."""
    destination = tmp_path / "east"
    retained = destination / "retained" / mirror.CONTROL
    retained.mkdir(parents=True)
    entry = retained / "unsupported"
    if kind == "file link":
        entry.symlink_to(source / "IHV/SORTED/image.dat")
    elif kind == "directory link":
        entry.symlink_to(source / "IHV", target_is_directory=True)
    elif kind == "newline":
        (retained / "line\nbreak").touch()
    else:
        os.mkfifo(entry)

    def unexpected_transfer(*_args, **_kwargs):
        pytest.fail("Transfer started before destination validation completed.")

    monkeypatch.setattr(dest, "run_rclone", unexpected_transfer)
    with pytest.raises(ValueError, match="unsafe|link or special file"):
        writer.copy_media(
            source,
            destination,
            minimum_files=1,
            minimum_bytes=1,
            reserve_bytes=0,
            bwlimit="off",
        )
    assert not (destination / mirror.CONTROL / "latest-success.json").exists()


class _NoStatEntry:
    """A directory entry that gives its type from the listing and refuses a stat call."""

    def __init__(self, entry: os.DirEntry) -> None:
        self._entry = entry
        self.name, self.path = entry.name, entry.path

    def is_dir(self, *, follow_symlinks: bool = True) -> bool:
        return self._entry.is_dir(follow_symlinks=follow_symlinks)

    def is_file(self, *, follow_symlinks: bool = True) -> bool:
        return self._entry.is_file(follow_symlinks=follow_symlinks)

    def is_symlink(self) -> bool:
        return self._entry.is_symlink()

    def stat(self, *, follow_symlinks: bool = True) -> os.stat_result:
        pytest.fail("The destination walk must read each entry type from its listing.")


class _NoStatListing:
    """A directory listing that gives entries which refuse a stat call."""

    def __init__(self, listing) -> None:
        self._listing = listing

    def __enter__(self) -> _NoStatListing:
        return self

    def __exit__(self, *_exc: object) -> None:
        self._listing.close()

    def __iter__(self) -> _NoStatListing:
        return self

    def __next__(self) -> _NoStatEntry:
        return _NoStatEntry(next(self._listing))

    def close(self) -> None:
        self._listing.close()


def test_the_destination_walk_reads_entry_types_without_a_stat_for_each_entry(
    source, tmp_path, monkeypatch
):
    """Read each destination entry type from its directory listing, not with one stat each.

    The sequential scan read the East directories one at a time from the West writer. It also
    called stat for each of 1.02 million files. On December 9 it took 45 minutes before the
    attempt started.
    """
    destination = tmp_path.resolve() / "east"
    copy(source, destination)
    real_scandir, real_scan = os.scandir, writer.scan_source

    def scan_source(root: Path) -> tuple[dict, list[str]]:
        assert root != destination, "The destination must not use the sequential scan."
        return real_scan(root)

    monkeypatch.setattr(writer, "scan_source", scan_source)
    monkeypatch.setattr(os, "scandir", lambda *args: _NoStatListing(real_scandir(*args)))
    receipt = copy(source, destination)
    assert (
        mirror.verify_media(destination, expected_receipt_sha256=receipt["receipt_sha256"])[
            "verified_files"
        ]
        == 5
    )


def test_the_destination_walk_reads_under_writer_lock(source, tmp_path, monkeypatch):
    """Read four destination directories concurrently while excluding other writers."""
    destination = tmp_path.resolve() / "east"
    for index in range(4):
        (destination / f"part-{index}" / mirror.CONTROL).mkdir(parents=True)
    barrier = Barrier(4, timeout=8)
    open_dir = os.open

    def inspect_open(path, flags, *args, **kwargs):
        if (
            isinstance(path, Path)
            and path.parent == destination
            and path.name.startswith("part-")
        ):
            with (
                pytest.raises(BlockingIOError),
                dest.destination_lock(destination, shared=False),
            ):
                pytest.fail("Destination validation must hold the writer lock.")
            barrier.wait()
        return open_dir(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", inspect_open)
    receipt = writer.copy_media(
        source,
        destination,
        minimum_files=1,
        minimum_bytes=1,
        reserve_bytes=0,
        bwlimit="off",
    )
    assert (
        mirror.verify_media(destination, expected_receipt_sha256=receipt["receipt_sha256"])[
            "verified_files"
        ]
        == 5
    )


def test_source_floor_and_reserve_fail_before_copy(source, tmp_path):
    """Fail before the copy when the source is below its floor or space is below reserve."""
    destination = tmp_path / "east"
    with pytest.raises(ValueError, match="floor"):
        writer.copy_media(
            source,
            destination,
            minimum_files=100,
            minimum_bytes=1,
            reserve_bytes=0,
            bwlimit="off",
        )
    with pytest.raises(RuntimeError, match="space"):
        writer.copy_media(
            source,
            destination,
            minimum_files=1,
            minimum_bytes=1,
            reserve_bytes=10**20,
            bwlimit="off",
        )
    assert not (destination / ".ihv-mirror/latest-success.json").exists()


def test_existing_pacific_paths_update_without_moving_or_deleting_old_files(source, tmp_path):
    """Update Pacific files in place, keep old versions, and delete no legacy file."""
    destination = tmp_path / "pacific"
    (destination / "IHV/SORTED").mkdir(parents=True)
    old = destination / "IHV/SORTED/image.dat"
    old.write_bytes(b"previous Pacific version")
    legacy = destination / "retained-legacy-only.dat"
    legacy.write_bytes(b"preserve")
    copy(source, destination)
    assert old.read_bytes() == b"image original"
    assert legacy.read_bytes() == b"preserve"
    assert not (destination / "current").exists()
    assert any(
        p.read_bytes() == b"previous Pacific version"
        for p in (destination / ".ihv-mirror/versions").rglob("image.dat")
    )


def test_same_size_corruption_with_preserved_mtime_is_repaired_and_retained(source, tmp_path):
    """Repair same-size damage that kept its mtime, and keep the damaged copy as a version."""
    import os

    destination = tmp_path / "east"
    copy(source, destination)
    path = destination / "IHV/SORTED/image.dat"
    before = path.stat()
    corrupt = b"x" * before.st_size
    path.write_bytes(corrupt)
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
    result = copy(source, destination)
    assert path.read_bytes() == b"image original"
    assert any(
        p.read_bytes() == corrupt
        for p in (destination / ".ihv-mirror/versions").rglob("image.dat")
    )
    assert (
        mirror.verify_media(destination, expected_receipt_sha256=result["receipt_sha256"])[
            "verified_files"
        ]
        == 5
    )


def test_reserved_source_control_path_fails_before_copy(source, tmp_path):
    """Reject a source that holds the reserved ``.ihv-mirror`` control path."""
    (source / ".ihv-mirror").mkdir()
    with pytest.raises(ValueError):
        copy(source, tmp_path / "east")
