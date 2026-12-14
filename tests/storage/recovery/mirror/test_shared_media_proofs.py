"""Reuse verified file proofs only while the source and destination files stay the same."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from storage.recovery.mirror import shared_media_destination as dest
from storage.recovery.mirror import shared_media_writer as writer
from storage.recovery.mirror import shared_media_mirror as mirror
from storage.recovery.mirror import shared_media_proofs as proof_store

ALL_FILES = {
    "IHV/SORTED/image.dat",
    "IHV_UPLOAD/# retained.txt",
    "IHV_UPLOAD/; retained.txt",
    "IHV_UPLOAD/ leading and trailing ",
    "IHV_UPLOAD/zero",
}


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


def copy(source: Path, destination: Path, **options) -> dict:
    return writer.copy_media(
        source,
        destination,
        minimum_files=1,
        minimum_bytes=1,
        reserve_bytes=0,
        bwlimit="off",
        **options,
    )


def record_reads(monkeypatch: pytest.MonkeyPatch, *, fail_hashsum: int = 0) -> list:
    """Record the files that each hash and comparison command reads."""
    calls: list[tuple[str, set[str]]] = []
    real = dest.run_rclone

    def record(command: list[str], *, lock_fd: int) -> None:
        if command[0] == "hashsum":
            selection = Path(command[command.index("--files-from-raw") + 1])
            calls.append(("hashsum", set(selection.read_text().splitlines())))
            if fail_hashsum and sum(kind == "hashsum" for kind, _ in calls) == fail_hashsum:
                raise subprocess.CalledProcessError(2, command)
        elif command[0] == "checksum":
            listed = Path(command[2]).read_text().splitlines()
            calls.append(("checksum", {line[66:] for line in listed}))
        real(command, lock_fd=lock_fd)

    monkeypatch.setattr(dest, "run_rclone", record)
    return calls


def hashed(calls: list) -> set[str]:
    return set().union(*(names for kind, names in calls if kind == "hashsum"))


def proof_rows(destination: Path) -> list:
    return [
        json.loads(line)
        for line in (destination / proof_store.STORE).read_text().splitlines()[1:]
    ]


def verified_files(destination: Path, result: dict) -> int:
    receipt = result["receipt_sha256"]
    return mirror.verify_media(destination, expected_receipt_sha256=receipt)["verified_files"]


def test_unchanged_second_run_reads_no_file_contents(source, tmp_path, monkeypatch):
    """A run with no changed source or destination file reads no file contents."""
    destination = tmp_path / "east"
    copy(source, destination)
    calls = record_reads(monkeypatch)
    second = copy(source, destination)
    assert calls == []
    assert second["files"] == 5
    assert verified_files(destination, second) == 5


def test_changed_source_file_is_the_only_file_read_again(source, tmp_path, monkeypatch):
    """A second run hashes and compares again only the source file that changed."""
    destination = tmp_path / "east"
    copy(source, destination)
    (source / "IHV/SORTED/image.dat").write_bytes(b"image replacement")
    calls = record_reads(monkeypatch)
    second = copy(source, destination)
    assert hashed(calls) == {"IHV/SORTED/image.dat"}
    compared = [names for kind, names in calls if kind == "checksum"]
    assert compared and all(names == {"IHV/SORTED/image.dat"} for names in compared)
    assert (destination / "IHV/SORTED/image.dat").read_bytes() == b"image replacement"
    assert verified_files(destination, second) == 5


def test_destination_rewrite_voids_its_proof(source, tmp_path, monkeypatch):
    """A destination rewrite with the same bytes and mtime voids the proof of that file."""
    destination = tmp_path / "east"
    copy(source, destination)
    path = destination / "IHV/SORTED/image.dat"
    before = path.stat()
    path.write_bytes(path.read_bytes())
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
    calls = record_reads(monkeypatch)
    copy(source, destination)
    assert hashed(calls) == {"IHV/SORTED/image.dat"}


def test_source_rewrite_with_the_same_bytes_and_mtime_is_read_again(
    source, tmp_path, monkeypatch
):
    """A source rewrite that keeps its bytes and mtime still makes the next run read it."""
    destination = tmp_path / "east"
    copy(source, destination)
    path = source / "IHV_UPLOAD/; retained.txt"
    before = path.stat()
    path.write_bytes(path.read_bytes())
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
    calls = record_reads(monkeypatch)
    copy(source, destination)
    assert hashed(calls) == {"IHV_UPLOAD/; retained.txt"}


def test_invalid_header_falls_back_to_full_verification(source, tmp_path, monkeypatch):
    """A bad store header makes the run read every file again, then reuse the new proofs."""
    destination = tmp_path / "east"
    copy(source, destination)
    store = destination / proof_store.STORE
    store.write_text(store.read_text().replace('{"schema":1}', '{"schema":2}', 1))
    calls = record_reads(monkeypatch)
    copy(source, destination)
    assert hashed(calls) == ALL_FILES
    calls.clear()
    copy(source, destination)
    assert calls == []


def test_failed_run_keeps_the_proofs_of_finished_batches(source, tmp_path, monkeypatch):
    """A failed run keeps the proofs of its finished batches, so the next run skips them."""
    destination = tmp_path / "east"
    calls = record_reads(monkeypatch, fail_hashsum=3)
    with pytest.raises(subprocess.CalledProcessError):
        copy(source, destination, proof_batch_files=1)
    finished = set().union(*[names for kind, names in calls if kind == "hashsum"][:2])
    assert finished and finished < ALL_FILES
    assert not (destination / mirror.CONTROL / "latest-success.json").exists()
    calls = record_reads(monkeypatch)
    result = copy(source, destination)
    assert hashed(calls) == ALL_FILES - finished
    assert verified_files(destination, result) == 5


@pytest.mark.parametrize(
    ("seconds_per_file", "bytes_per_second", "limit", "sizes"),
    [(10, float("inf"), 30, [3, 2]), (0, 1, 30, [3, 2]), (0, 1, 8, [1, 1, 1, 1, 1])],
    ids=["each-file", "each-byte", "files-over-the-limit"],
)
def test_a_batch_ends_before_a_file_that_would_pass_the_read_time_limit(
    source, tmp_path, monkeypatch, seconds_per_file, bytes_per_second, limit, sizes
):
    """A failure loses at most one batch, so the estimated read time sets the batch size.

    In path order the source files hold 14, 6, 9, 14, and 0 bytes. A file whose estimate
    alone passes the limit is a batch by itself.
    """
    monkeypatch.setattr(writer, "_SECONDS_PER_FILE", seconds_per_file)
    monkeypatch.setattr(writer, "_BYTES_PER_SECOND", bytes_per_second)
    calls = record_reads(monkeypatch)
    result = copy(source, tmp_path / "east", proof_batch_seconds=limit)
    batches = [names for kind, names in calls if kind == "hashsum"]
    assert [len(names) for names in batches] == sizes
    assert set().union(*batches) == ALL_FILES
    assert verified_files(tmp_path / "east", result) == 5


def test_each_batch_logs_its_files_and_bytes(source, tmp_path, capsys):
    """The batch sizes and stage times in the Job log give the read rates for the estimate."""
    copy(source, tmp_path / "east", proof_batch_files=2)
    records = [
        json.loads(line) for line in capsys.readouterr().out.splitlines() if line[:1] == "{"
    ]
    starts = [row for row in records if row.get("stage") == "source-checksums"]
    assert [(row["files"], row["bytes"]) for row in starts] == [(2, 20), (2, 23), (1, 0)]


def test_a_batch_ends_at_the_file_limit_below_the_time_limit(source, tmp_path, monkeypatch):
    """The comparison memory grows with the file count, so small files also close a batch."""
    destination = tmp_path / "east"
    calls = record_reads(monkeypatch)
    result = copy(source, destination, proof_batch_files=2)
    batches = [names for kind, names in calls if kind == "hashsum"]
    assert [len(names) for names in batches] == [2, 2, 1]
    assert set().union(*batches) == ALL_FILES
    assert verified_files(destination, result) == 5


def test_a_pass_without_a_relay_reads_the_full_source_inventory_once(
    source, tmp_path, monkeypatch
):
    """A batch reads only the identities of its own files, so a small batch stays cheap."""
    scans = []
    real = writer.scan_source

    def record(root: Path, **options) -> tuple:
        if root == source.resolve():
            scans.append(root)
        return real(root, **options)

    monkeypatch.setattr(writer, "scan_source", record)
    result = copy(source, tmp_path / "east", proof_batch_files=1)
    # One scan before the seed copy, one after it, and one at the end of the only pass.
    assert len(scans) == 3
    assert verified_files(tmp_path / "east", result) == 5


@pytest.mark.parametrize("stage", ["hashsum", "checksum"])
def test_a_file_changed_after_its_check_keeps_only_the_proof_of_its_new_version(
    source, tmp_path, monkeypatch, stage
):
    """A batch records a proof only for a version unchanged from its hash to its comparison."""
    destination = tmp_path / "east"
    changed = "IHV/SORTED/image.dat"
    original = dest.run_rclone
    moved = False

    def change(command, **kwargs):
        nonlocal moved
        out = original(command, **kwargs)
        if command[0] == stage and not moved:
            moved = True
            (source / changed).write_bytes(b"refreshed overnight")
        return out

    monkeypatch.setattr(dest, "run_rclone", change)
    result = copy(source, destination)
    hashes = [row[1] for row in proof_rows(destination) if row[0] == changed]
    assert hashes == [hashlib.sha256(b"refreshed overnight").hexdigest()]
    assert verified_files(destination, result) == 5


def test_a_mismatch_with_an_unchanged_source_fails_without_a_proof(
    source, tmp_path, monkeypatch
):
    """A copy that differs from its unchanged source fails the run and records no proof."""
    destination = tmp_path / "east"
    damaged = "IHV/SORTED/image.dat"
    original = dest.run_rclone

    def damage(command, **kwargs):
        out = original(command, **kwargs)
        if command[0] == "copy":
            (destination / damaged).write_bytes(b"damaged destination")
        return out

    monkeypatch.setattr(dest, "run_rclone", damage)
    with pytest.raises(RuntimeError, match="destination comparison failed"):
        copy(source, destination)
    assert damaged not in {row[0] for row in proof_rows(destination)}
    assert not (destination / mirror.CONTROL / "latest-success.json").exists()


@pytest.mark.parametrize(
    ("limit", "value"),
    [
        ("proof_batch_seconds", 0),
        ("proof_batch_seconds", float("nan")),
        ("proof_batch_files", 0),
    ],
)
def test_an_invalid_batch_limit_is_rejected(source, tmp_path, limit, value):
    """Every comparison with NaN is false, so NaN would turn off the time limit."""
    with pytest.raises(ValueError, match="proof batch"):
        copy(source, tmp_path / "east", **{limit: value})


def test_cut_off_last_line_keeps_the_earlier_proofs(source, tmp_path, monkeypatch):
    """The store drops a cut-off last proof line and keeps each complete proof before it."""
    destination = tmp_path / "east"
    copy(source, destination)
    store = destination / proof_store.STORE
    with store.open("a") as stream:
        stream.write('["IHV/SORTED/image.dat","')
    calls = record_reads(monkeypatch)
    copy(source, destination)
    assert calls == []
    assert store.read_text().endswith("]\n")


def test_damaged_line_keeps_the_proofs_before_it(source, tmp_path, monkeypatch):
    """The store keeps the proofs before a damaged line, so the run reads only later files."""
    destination = tmp_path / "east"
    copy(source, destination)
    store = destination / proof_store.STORE
    header, *lines = store.read_bytes().splitlines(keepends=True)
    # A node failure during an append can leave a long run of zero bytes.
    store.write_bytes(header + b"".join(lines[:2]) + b"\0" * 70000 + b"".join(lines[2:]))
    calls = record_reads(monkeypatch)
    copy(source, destination)
    assert hashed(calls) == {json.loads(line)[0] for line in lines[2:]}
    calls.clear()
    copy(source, destination)
    assert calls == []


def test_a_destination_size_change_records_no_proof(source, tmp_path):
    """A destination file whose size no longer matches the source gets no proof."""
    destination = tmp_path / "east"
    copy(source, destination)
    files, _ = writer.scan_source(source)
    assert set(proof_store.load_proofs(destination, files)) == ALL_FILES
    (destination / "IHV/SORTED/image.dat").write_bytes(b"longer than the source file")
    proof = {"IHV/SORTED/image.dat": {"size": 14, "sha256": "0" * 64}}
    proof_store.record_proofs(destination, proof, files)
    assert [row[0] for row in proof_rows(destination)].count("IHV/SORTED/image.dat") == 1


def test_failed_load_leaves_no_temporary_file(source, tmp_path):
    """A proof load that fails removes its temporary store file, so no partial store stays."""
    destination = tmp_path / "east"
    copy(source, destination)
    store = destination / proof_store.STORE
    store.unlink()
    store.mkdir()
    files, _ = writer.scan_source(source)
    with pytest.raises(OSError):
        proof_store.load_proofs(destination, files)
    assert not list(store.parent.glob("*.incoming"))


def test_batches_create_only_missing_destination_directories(source, tmp_path, monkeypatch):
    """A cold East directory lookup costs one metadata round trip, so skip known ones."""
    destination = tmp_path / "east"
    copy(source, destination)
    (destination / proof_store.STORE).unlink()
    (source / "IHV_UPLOAD/new/empty").mkdir(parents=True)
    created: list[str] = []
    real_mkdir = Path.mkdir

    def record(path: Path, *args, **kwargs) -> None:
        if path != destination and path.is_relative_to(destination):
            relative = path.relative_to(destination)
            if relative.parts[0] != mirror.CONTROL:
                created.append(relative.as_posix())
        real_mkdir(path, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", record)
    calls = record_reads(monkeypatch)
    result = copy(source, destination, proof_batch_files=1)
    assert sum(kind == "hashsum" for kind, _ in calls) > 1
    assert created == ["IHV_UPLOAD/new", "IHV_UPLOAD/new/empty"]
    assert (destination / "IHV_UPLOAD/new/empty").is_dir()
    assert verified_files(destination, result) == 5


def test_a_destination_file_where_the_source_has_a_directory_still_fails(source, tmp_path):
    """A destination file where the source has a directory fails the run and stays in place."""
    destination = tmp_path / "east"
    copy(source, destination)
    (destination / "IHV/SORTED/empty").rmdir()
    (destination / "IHV/SORTED/empty").write_bytes(b"file")
    with pytest.raises(FileExistsError):
        copy(source, destination)
    assert not (destination / "IHV/SORTED/empty").is_dir()
