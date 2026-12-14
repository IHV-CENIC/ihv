"""Verify the normal copy path with independent filesystem proof readers."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from threading import Barrier, Event

import pytest

from storage.recovery.mirror import shared_media_writer as writer
from storage.recovery.mirror import shared_media_mirror as mirror
from storage.recovery.mirror import shared_media_verification as proof


SESSION = "20261126T035500Z-" + "2" * 32


def test_copy_cli_uses_remote_proofs_and_verifies_its_repairs(tmp_path: Path) -> None:
    """Repair bad files from remote reader proofs, keep old copies, and pass a readback."""
    assert shutil.which("rclone")
    source, destination = tmp_path / "source", tmp_path / "east"
    for root in (source, destination):
        (root / "IHV").mkdir(parents=True)
        (root / "IHV_UPLOAD").mkdir()
    source_file = source / "IHV" / "capture.dat"
    target_file = destination / "IHV" / "capture.dat"
    source_file.write_bytes(b"good")
    target_file.write_bytes(b"evil")
    os.utime(target_file, ns=(source_file.stat().st_atime_ns, source_file.stat().st_mtime_ns))
    (source / "IHV_UPLOAD" / "missing.dat").write_bytes(b"copy this")
    (destination / "IHV_UPLOAD" / "retained.dat").write_bytes(b"keep this")
    relay = destination / mirror.CONTROL / "verification"
    relay.mkdir(parents=True)

    cmd = [
        sys.executable,
        "-B",
        str(Path(mirror.__file__).resolve()),
        "copy",
        "--source",
        str(source),
        "--destination",
        str(destination),
        "--minimum-bytes",
        "1",
        "--reserve-bytes",
        "0",
        "--bwlimit",
        "off",
        "--verification-session",
        SESSION,
        "--west-claim",
        "west-uid",
        "--east-claim",
        "east-uid",
        "--west-readers",
        "1",
        "--east-readers",
        "1",
        "--verification-timeout",
        "12",
    ]
    with ThreadPoolExecutor(max_workers=2) as workers:
        roles = [
            workers.submit(proof.read_shards, root, relay, SESSION, role, claim, 0, timeout=15)
            for root, role, claim in (
                (source, "west", "west-uid"),
                (destination, "east", "east-uid"),
            )
        ]
        output = subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=18)
        for role in roles:
            role.result(timeout=15)

    stages = [json.loads(line) for line in output.stdout.splitlines() if line.startswith("{")]
    assert any(line.get("stage") == "distributed-checksums" for line in stages)
    assert target_file.read_bytes() == b"good"
    previous = list((destination / mirror.CONTROL / "versions").rglob("capture.dat"))
    assert len(previous) == 1 and previous[0].read_bytes() == b"evil"
    assert (destination / "IHV_UPLOAD" / "retained.dat").read_bytes() == b"keep this"
    assert (destination / "IHV_UPLOAD" / "missing.dat").read_bytes() == b"copy this"
    pointer = stages[-1]
    assert pointer["files"] == 2
    shutil.rmtree(source)
    assert (
        mirror.verify_media(destination, expected_receipt_sha256=pointer["receipt_sha256"])[
            "verified_files"
        ]
        == 2
    )


def test_missing_remote_proof_preserves_previous_success(tmp_path: Path) -> None:
    """Keep the previous success pointer when remote checksum reports do not arrive."""
    source = tmp_path / "source"
    (source / "IHV").mkdir(parents=True)
    (source / "IHV_UPLOAD").mkdir()
    (source / "IHV" / "capture.dat").write_bytes(b"payload")
    destination = tmp_path / "east"
    kwargs = dict(minimum_files=1, minimum_bytes=1, reserve_bytes=0, bwlimit="off")
    writer.copy_media(source, destination, **kwargs)
    pointer = destination / mirror.CONTROL / "latest-success.json"
    original = pointer.read_bytes()
    # A changed file has no stored proof, so the run must wait for remote reports.
    (source / "IHV" / "capture.dat").write_bytes(b"replacement")
    session = proof.RelayConfig(SESSION, "west-uid", "east-uid", 1, 1, timeout=0.1)
    with pytest.raises(TimeoutError, match="checksum reports"):
        writer.copy_media(source, destination, verification_relay=session, **kwargs)
    assert pointer.read_bytes() == original


@pytest.mark.parametrize("during_merge", [False, True], ids=["reader", "writer"])
def test_east_metadata_checks_overlap_and_keep_proof_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, during_merge: bool
) -> None:
    """Overlap East metadata reads, keep proofs in path order, and reject a changed file."""
    source = tmp_path / "west"
    destination = tmp_path / "east"
    for root in (source, destination):
        (root / "IHV").mkdir(parents=True)
    (destination / mirror.CONTROL).mkdir()

    files = {"IHV/a.dat": b"first", "IHV/z.dat": b"last"}
    pending = {}
    for name, content in files.items():
        (source / name).write_bytes(content)
        (destination / name).write_bytes(content)
        info = (source / name).stat()
        pending[name] = {
            "size": info.st_size,
            "mtime_ns": info.st_mtime_ns,
            "ctime_ns": info.st_ctime_ns,
            "inode": info.st_ino,
        }

    east = destination.resolve()
    simultaneous_stats = Barrier(2)
    original_identity = proof._identity
    merging = False

    def check_identity(root: Path, name: str) -> proof.Fingerprint | None:
        if root == east and merging == during_merge:
            # Model two slow metadata reads without relying on wall-clock speed.
            simultaneous_stats.wait(timeout=6)
        return original_identity(root, name)

    monkeypatch.setattr(proof, "_identity", check_identity)
    config = proof.RelayConfig(SESSION, "west-uid", "east-uid", 1, 1, timeout=12)
    with proof.relay_session(destination, config) as relay, ThreadPoolExecutor(2) as workers:
        assert relay is not None
        readers = [
            workers.submit(
                proof.read_shards,
                root,
                relay.directory.parent,
                SESSION,
                role,
                claim,
                0,
                timeout=15,
                proof_round=1,
            )
            for root, role, claim in (
                (source, "west", "west-uid"),
                (destination, "east", "east-uid"),
            )
        ]
        try:
            plan = relay.collect(pending, 1, 10_000)
            _, _, east_shards = plan
            if during_merge:
                merging = True
                checked, repairs = proof.reconcile(relay, plan, 1, pending, tmp_path)
                assert list(checked) == list(files)
                assert not repairs
                assert [row["sha256"] for row in checked.values()] == [
                    sha256(content).hexdigest() for content in files.values()
                ]

                original_actions = (tmp_path / "actions.jsonl").read_bytes()
                (destination / "IHV" / "z.dat").write_bytes(b"changed")
                with pytest.raises(ValueError, match="writer's file identity"):
                    proof.reconcile(relay, plan, 1, pending, tmp_path)
                assert (tmp_path / "actions.jsonl").read_bytes() == original_actions
            relay.finish()
        finally:
            for reader in reversed(readers):
                reader.result(timeout=15)

    (shard,) = east_shards
    rows = [json.loads(line) for line in shard.report.read_text().splitlines()[1:]]
    assert [(row[0], row[1], row[2]) for row in rows] == [
        (name, "hashed", sha256(content).hexdigest()) for name, content in files.items()
    ]


@pytest.mark.parametrize("one_round", [False, True])
def test_parallel_copy_rechecks_only_changed_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, one_round: bool
) -> None:
    """Verify West changes with persistent readers or fresh workers for each round."""
    source, destination = tmp_path / "source", tmp_path / "east"
    (source / "IHV").mkdir(parents=True)
    (source / "IHV_UPLOAD").mkdir()
    changed = source / "IHV" / "changed.dat"
    changed.write_bytes(b"older version")
    stable = source / "IHV" / "stable.dat"
    stable.write_bytes(b"verified once")
    first = writer.copy_media(
        source, destination, minimum_files=1, minimum_bytes=1, reserve_bytes=0, bwlimit="off"
    )
    # A rewrite makes each stored proof invalid, so round one must check both paths.
    for path in (changed, stable):
        path.write_bytes(path.read_bytes())
    original_receipt = destination / first["receipt"]
    original_bytes = original_receipt.read_bytes()
    session = first["run_id"]
    relay = destination / mirror.CONTROL / "verification"
    relay.mkdir()
    original = proof.reconcile
    consumed_first = Event()
    released = Event()

    def refresh_after_first_proofs(active, plan, attempt, files, workspace):
        outcome = original(active, plan, attempt, files, workspace)
        if attempt == 1:
            if one_round:
                consumed_first.set()
                assert released.wait(8), "Round-one readers did not exit."
            changed.write_bytes(b"new West version")
        return outcome

    monkeypatch.setattr(proof, "reconcile", refresh_after_first_proofs)
    config = proof.RelayConfig(session, "west-uid", "east-uid", 1, 1, timeout=10)
    with ThreadPoolExecutor(max_workers=3) as workers:

        def start_readers(**options):
            return [
                workers.submit(
                    proof.read_shards,
                    data,
                    relay,
                    session,
                    role,
                    claim,
                    0,
                    timeout=15,
                    **options,
                )
                for data, role, claim in (
                    (source, "west", "west-uid"),
                    (destination, "east", "east-uid"),
                )
            ]

        readers = start_readers(proof_round=1) if one_round else start_readers()
        copy_future = workers.submit(
            writer.copy_media,
            source,
            destination,
            minimum_files=1,
            minimum_bytes=1,
            reserve_bytes=0,
            bwlimit="off",
            verification_relay=config,
        )
        if one_round:
            for reader in readers:
                reader.result(timeout=8)
            assert consumed_first.wait(8)
            assert not copy_future.done()
            assert not (relay / session / "2" / "ready.json").exists()
            old_report = relay / session / "1" / "west-0.report"
            saved_report = old_report.read_bytes()
            old_report.unlink()
            try:
                with pytest.raises(RuntimeError, match="earlier checksum report is missing"):
                    proof.read_shards(
                        source, relay, session, "west", "west-uid", 0, timeout=1, proof_round=2
                    )
            finally:
                old_report.write_bytes(saved_report)
            released.set()
            readers = start_readers(proof_round=2)
        receipt = copy_future.result(timeout=15)
        for reader in readers:
            reader.result(timeout=15)

    assert receipt["run_id"] != session
    assert original_receipt.read_bytes() == original_bytes
    first_plan = relay / session / "1" / "planned.jsonl"
    assert [json.loads(line)[0] for line in first_plan.read_text().splitlines()] == [
        "IHV/changed.dat",
        "IHV/stable.dat",
    ]
    second_plan = relay / session / "2" / "planned.jsonl"
    assert [json.loads(line)[0] for line in second_plan.read_text().splitlines()] == [
        "IHV/changed.dat"
    ]
    assert (destination / "IHV" / "changed.dat").read_bytes() == b"new West version"
    assert (
        mirror.verify_media(destination, expected_receipt_sha256=receipt["receipt_sha256"])[
            "verified_files"
        ]
        == 2
    )


def test_wrong_east_mount_cannot_qualify_copy(tmp_path: Path) -> None:
    """Refuse proofs from an East reader on the wrong mount, and keep the old success."""
    source, destination, wrong = (tmp_path / name for name in ("source", "east", "wrong"))
    for root in (source, destination, wrong):
        (root / "IHV").mkdir(parents=True)
        (root / "IHV_UPLOAD").mkdir()
    original = source / "IHV" / "capture"
    original.write_bytes(b"good")
    (wrong / "IHV" / "capture").write_bytes(b"good")
    params = dict(minimum_files=1, minimum_bytes=1, reserve_bytes=0, bwlimit="off")
    writer.copy_media(source, destination, **params)
    pointer = destination / mirror.CONTROL / "latest-success.json"
    old_pointer = pointer.read_bytes()
    corrupt = destination / "IHV" / "capture"
    corrupt.write_bytes(b"evil")
    os.utime(corrupt, ns=(original.stat().st_atime_ns, original.stat().st_mtime_ns))
    relay = destination / mirror.CONTROL / "verification"
    relay.mkdir()
    config = proof.RelayConfig(SESSION, "west-uid", "east-uid", 1, 1, timeout=1)
    with ThreadPoolExecutor(max_workers=2) as workers:
        bad_reader = workers.submit(
            proof.read_shards, wrong, relay, SESSION, "east", "east-uid", 0, timeout=3
        )
        good_reader = workers.submit(
            proof.read_shards, source, relay, SESSION, "west", "west-uid", 0, timeout=3
        )
        with pytest.raises(TimeoutError, match="checksum reports"):
            writer.copy_media(source, destination, verification_relay=config, **params)
        with pytest.raises(ValueError, match="writer's destination"):
            bad_reader.result(timeout=4)
        with pytest.raises(RuntimeError, match="closed without completing"):
            good_reader.result(timeout=4)
    assert pointer.read_bytes() == old_pointer


def test_writer_timeout_covers_all_attempts(tmp_path: Path, monkeypatch) -> None:
    """Give all collect attempts one deadline, set when the relay starts."""
    (tmp_path / mirror.CONTROL).mkdir()
    timeticks = iter((100.0, 101.0, 102.0))
    monkeypatch.setattr(proof, "monotonic", lambda: next(timeticks))
    deadlines = []

    def stop(deadline: float, _message: str) -> None:
        deadlines.append(deadline)
        raise TimeoutError

    monkeypatch.setattr(proof, "_wait", stop)
    relay = proof.VerificationRelay(
        tmp_path, proof.RelayConfig(SESSION, "west-uid", "east-uid", 1, 1, timeout=12)
    )
    entry = {"size": 1, "mtime_ns": 5, "ctime_ns": 8, "inode": 9}
    for attempt in (1, 2):
        with pytest.raises(TimeoutError):
            relay.collect({"IHV/file": entry}, attempt, 10000)
    assert deadlines == [112.0, 112.0]
