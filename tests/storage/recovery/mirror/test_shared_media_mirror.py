"""Exercise complete file receipts, retained versions and copy ownership."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from threading import Barrier

import pytest
import yaml

from storage.recovery.mirror import shared_media_destination as dest
from storage.recovery.mirror import shared_media_writer as writer
from storage.recovery.mirror import shared_media_mirror as mirror
from tests.support.k8s_manifest_support import (
    manifest_documents,
    manifest_resource,
    pod_spec_of,
)


@pytest.fixture
def source(tmp_path: Path) -> Path:
    root = tmp_path / "source"
    (root / "IHV/SORTED/empty").mkdir(parents=True)
    (root / "IHV_UPLOAD").mkdir()
    for name, content in {
        "IHV/SORTED/image.dat": b"image original",
        "IHV_UPLOAD/# retained.txt": b"hash name",
        "IHV_UPLOAD/; retained.txt": b"semicolon name",
        "IHV_UPLOAD/ leading and trailing ": b"spaces",
        "IHV_UPLOAD/zero": b"",
    }.items():
        (root / name).write_bytes(content)
    return root


@pytest.fixture(autouse=True)
def real_rclone() -> None:
    assert shutil.which("rclone"), "The native file-copy tests require rclone."


def copy(source: Path, destination: Path) -> dict:
    return writer.copy_media(
        source, destination, minimum_files=1, minimum_bytes=1, reserve_bytes=0, bwlimit="off"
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


def test_corrupt_destination_fails_independent_readback(source, tmp_path):
    """Fail the readback when a destination file differs from its receipt."""
    destination = tmp_path / "east"
    result = copy(source, destination)
    (destination / "IHV/SORTED/image.dat").write_bytes(b"corrupted")
    with pytest.raises((ValueError, RuntimeError, subprocess.CalledProcessError)):
        mirror.verify_media(destination, expected_receipt_sha256=result["receipt_sha256"])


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


def _east_mirror_document(kind: str) -> dict:
    """Return the document of this kind from the East mirror manifest."""
    return manifest_resource(Path("storage/k8s/ihv-data-cephfs-east-mirror.yaml"), kind)


def test_deployed_copy_and_readback_keep_independent_mounts():
    """Mount West read-only in the copy and only a read-only East claim in the readback."""
    claim = _east_mirror_document("PersistentVolumeClaim")
    assert claim["metadata"]["name"] == "ihv-data-cephfs-east-v1"
    assert claim["spec"]["storageClassName"] == "rook-cephfs-east"
    assert claim["spec"]["resources"]["requests"]["storage"] == "10Ti"
    cron = _east_mirror_document("CronJob")
    assert cron["spec"]["concurrencyPolicy"] == "Forbid"
    assert cron["spec"]["suspend"] is True
    spec = pod_spec_of(cron)
    assert spec["automountServiceAccountToken"] is False
    volumes = {v["name"]: v for v in spec["volumes"]}
    assert volumes["source"]["persistentVolumeClaim"] == {
        "claimName": "ihv-data-cephfs-west-v1",
        "readOnly": True,
    }
    reader = yaml.safe_load(
        Path("storage/k8s/ihv-data-cephfs-east-readback.job.yaml").read_text()
    )
    reader_spec = pod_spec_of(reader)
    assert reader_spec["automountServiceAccountToken"] is False
    claims = [
        v["persistentVolumeClaim"]
        for v in reader_spec["volumes"]
        if "persistentVolumeClaim" in v
    ]
    assert claims == [{"claimName": "ihv-data-cephfs-east-v1", "readOnly": True}]


def test_east_writer_replaces_a_failed_pod_within_the_deadline():
    """A failed copy Pod gets a replacement Pod, not a failed run.

    Node remediation taints a failed node out of service, and the taint manager marks the
    evicted Pod DisruptionTarget=True. That Pod does not count as a failure. A command that
    exits nonzero counts as one failure, and the Job starts a replacement Pod up to 6 times
    within its deadline. A new writer loads the saved proofs and continues with the next
    unproven batch. The waits between retries start at 10 seconds and double, about 10 minutes
    in all, so they also cover a CephFS session of a lost Pod that still holds the lock. The
    reader Job retries each of its shards on its own.
    """
    job = _east_mirror_document("CronJob")["spec"]["jobTemplate"]["spec"]
    assert job["backoffLimit"] == 6
    assert job["activeDeadlineSeconds"] == 72000
    assert job["podFailurePolicy"] == {
        "rules": [
            {
                "action": "Ignore",
                "onPodConditions": [{"type": "DisruptionTarget", "status": "True"}],
            }
        ]
    }
    assert job["template"]["spec"]["restartPolicy"] == "Never"


def test_east_writer_memory_holds_a_batch_of_many_small_files():
    """The writer keeps 3 GiB, with the request equal to the limit.

    The writer holds the full source inventory and one proof batch in memory. On December 9
    a batch of 518,661 small files reached the 2 GiB limit, and the kernel stopped the writer
    9 seconds into its destination checksums. The comparison of a 170,567-file batch added
    0.5 GiB, so the large batch needs about 2.45 GiB. The lowest hourly mean use was 0.81 GiB.
    A limit of 4 GiB puts that hour near the 20% underuse alert.
    """
    (container,) = pod_spec_of(_east_mirror_document("CronJob"))["containers"]
    assert container["resources"]["requests"]["memory"] == "3Gi"
    assert container["resources"]["limits"]["memory"] == "3Gi"


def test_east_writer_cpu_fits_a_run_that_reuses_proofs():
    """The writer requests 1 core and may use 1.2, the most that a limit adds to a request.

    The run of December 13 reused the proofs of 1,021,069 files and read 7,565 changed files.
    It used 0.20 cores on average, 0.72 at p95, and 1.05 at peak, of a 2-core request. The
    underuse alert watches only Pods that request more than 1 core.
    """
    (container,) = pod_spec_of(_east_mirror_document("CronJob"))["containers"]
    assert container["resources"]["requests"]["cpu"] == "1"
    assert container["resources"]["limits"]["cpu"] == "1200m"


def test_east_writer_saves_the_log_of_a_failed_copy():
    """The writer runs the wrapper from its image, so a copy that fails keeps its log in S3.

    A copy that stops at its deadline also keeps its log. The writer needs no init container.
    The wrapper hides the S3 keys from the copy command and sends no message. The reader has no
    environment variables or credentials.
    """
    writer = pod_spec_of(_east_mirror_document("CronJob"))
    reader = pod_spec_of(
        yaml.safe_load(Path("storage/k8s/ihv-data-cephfs-east-readback.job.yaml").read_text())
    )
    (mirror,) = writer["containers"]
    assert "initContainers" not in writer
    assert mirror["command"] == [
        "python3",
        "-B",
        "/opt/ihv/failure-logging.pyz",
        "--",
        "python3",
        "-B",
        "/opt/ihv/shared_media_mirror.py",
        "copy",
    ]
    env = {entry["name"]: entry.get("value") for entry in mirror["env"]}
    assert "envFrom" not in mirror
    assert "SLACK_WEBHOOK_URL" not in env
    assert env["LOG_S3_BUCKET"] == "ihv-cenic"
    assert env["LOG_S3_PREFIX"] == "_logs"
    assert env["SEND_FAILURE_ALERTS"] == "0"
    assert env["PERSIST_COMMAND_LOGS_ONLY"] == "1"
    assert env["FAILURE_LOG_HIDE_S3_KEYS"] == "1"
    assert int(env["PERSIST_LOG_MAX_BYTES"]) > 0
    assert {"AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"} <= set(
        env["PERSIST_LOG_REDACT_ENV"].split(",")
    )
    upload_seconds = int(env["PERSIST_HELPER_TIMEOUT_SECONDS"])
    wrapper_term_wait_seconds = 10
    assert upload_seconds + wrapper_term_wait_seconds < writer["terminationGracePeriodSeconds"]
    (reader_container,) = reader["containers"]
    assert reader_container["image"] == mirror["image"]
    assert "env" not in reader_container
    assert "envFrom" not in reader_container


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


def test_pacific_uses_existing_claim_and_both_regional_schedules_are_daily():
    """Run both regional mirrors daily at 10:13 UTC, with Pacific on its existing claim."""
    docs = manifest_documents(Path("storage/k8s/ihv-data-cephfs-pacific-mirror.yaml"))
    assert not any(d["kind"] == "PersistentVolumeClaim" for d in docs)
    pacific = manifest_resource(docs, "CronJob")
    for region, claim in [("east", "ihv-data-cephfs-east-v1"), ("pacific", "ihv-data-cephfs")]:
        cron = manifest_resource(
            Path(f"storage/k8s/ihv-data-cephfs-{region}-mirror.yaml"), "CronJob"
        )
        assert cron["spec"]["schedule"] == "13 10 * * *"
        assert cron["spec"]["timeZone"] == "Etc/UTC"
        assert cron["spec"]["concurrencyPolicy"] == "Forbid"
        spec = pod_spec_of(cron)
        assert next(v for v in spec["volumes"] if v["name"] == "mirror")[
            "persistentVolumeClaim"
        ] == {"claimName": claim}
        reader = yaml.safe_load(
            Path(f"storage/k8s/ihv-data-cephfs-{region}-readback.job.yaml").read_text()
        )
        assert [
            v["persistentVolumeClaim"]
            for v in pod_spec_of(reader)["volumes"]
            if "persistentVolumeClaim" in v
        ] == [{"claimName": claim, "readOnly": True}]
    assert pacific["metadata"]["name"] == "ihv-data-mirror-pacific"
