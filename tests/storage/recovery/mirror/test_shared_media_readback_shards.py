"""Check that a sharded East readback reads each receipt file in exactly one shard."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest
import yaml

from storage.recovery.mirror import shared_media_destination as dest
from storage.recovery.mirror import shared_media_writer as writer
from storage.recovery.mirror import shared_media_mirror as mirror

SHARDS = 4
READER = Path("storage/k8s/ihv-data-cephfs-east-readback.job.yaml")


@pytest.fixture(autouse=True)
def real_rclone() -> None:
    assert shutil.which("rclone"), "The native file-copy tests require rclone."


@pytest.fixture
def copied(tmp_path: Path) -> tuple[Path, dict]:
    source = tmp_path / "source"
    for index in range(24):
        path = source / f"IHV/part-{index % 3}/file-{index:02d}.dat"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(f"content {index} ".encode() * (index + 1))
    (source / "IHV/empty").mkdir()
    (source / "IHV_UPLOAD").mkdir()
    destination = tmp_path / "east"
    result = writer.copy_media(
        source, destination, minimum_files=1, minimum_bytes=1, reserve_bytes=0, bwlimit="off"
    )
    return destination, result


def _read_shards(destination: Path, digest: str) -> list[dict]:
    return [
        mirror.verify_media(
            destination,
            expected_receipt_sha256=digest,
            shard=mirror.ReadbackShard(index, SHARDS),
        )
        for index in range(SHARDS)
    ]


def test_shards_read_every_receipt_file_exactly_once(copied, monkeypatch):
    """Each receipt file belongs to exactly one shard, and the shards add up to the totals."""
    destination, result = copied
    receipt = json.loads((destination / result["receipt"]).read_text())
    read_names: list[str] = []
    run_rclone = dest.run_rclone

    def record(command, *, lock_fd):
        read_names.extend(line[66:] for line in Path(command[2]).read_text().splitlines())
        run_rclone(command, lock_fd=lock_fd)

    monkeypatch.setattr(dest, "run_rclone", record)
    reads = _read_shards(destination, result["receipt_sha256"])

    assert sorted(read_names) == sorted(receipt["files"])
    assert sum(r["verified_files"] for r in reads) == result["files"] == 24
    assert sum(r["verified_bytes"] for r in reads) == result["bytes"]
    assert {r["receipt_sha256"] for r in reads} == {result["receipt_sha256"]}
    assert [r["shard"] for r in reads] == [f"{i}/{SHARDS}" for i in range(SHARDS)]
    assert sum(1 for r in reads if r["verified_files"]) > 1


def test_only_the_shard_that_holds_a_changed_file_fails(copied):
    """Only the shard that holds a destination file with changed bytes fails."""
    destination, result = copied
    path = destination / "IHV/part-1/file-04.dat"
    before = path.stat()
    path.write_bytes(b"x" * before.st_size)
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
    failed = []
    for index in range(SHARDS):
        try:
            mirror.verify_media(
                destination,
                expected_receipt_sha256=result["receipt_sha256"],
                shard=mirror.ReadbackShard(index, SHARDS),
            )
        except subprocess.CalledProcessError:
            failed.append(index)
    assert len(failed) == 1


def test_a_shard_checks_the_size_of_its_files_before_it_reads(copied):
    """A shard rejects a file whose size differs from the receipt before it reads any bytes."""
    destination, result = copied
    (destination / "IHV/part-2/file-05.dat").write_bytes(b"short")
    with pytest.raises(ValueError, match="The destination file identity differs"):
        _read_shards(destination, result["receipt_sha256"])


@pytest.mark.parametrize("shard", [(4, 4), (-1, 4), (0, 0)])
def test_reject_a_shard_outside_its_count(copied, shard):
    """Shard selection rejects a negative or too-large index and a count of zero."""
    destination, result = copied
    with pytest.raises(ValueError, match="The readback shard is invalid"):
        mirror.verify_media(destination, shard=mirror.ReadbackShard(*shard))


def test_cli_reads_the_shard_of_its_indexed_job_completion(monkeypatch):
    """The CLI takes the readback shard index from ``JOB_COMPLETION_INDEX``."""
    observed = {}

    def verify(destination, *, expected_receipt_sha256, shard):
        observed.update(digest=expected_receipt_sha256, shard=shard)
        return {}

    monkeypatch.setattr(mirror, "verify_media", verify)
    monkeypatch.setenv("JOB_COMPLETION_INDEX", "2")
    digest = "a" * 64
    argv = ["mirror", "verify", "--expected-receipt-sha256", digest, "--shard-count", "4"]
    monkeypatch.setattr(sys, "argv", argv)
    mirror.main()
    assert observed == {"digest": digest, "shard": mirror.ReadbackShard(2, 4)}


def _verify_cli(monkeypatch, result: dict) -> None:
    """Run ``mirror verify`` with a stub reader that returns ``result``."""
    monkeypatch.setattr(mirror, "verify_media", lambda destination, **_: result)
    monkeypatch.setattr(sys, "argv", ["mirror", "verify"])
    mirror.main()


def test_cli_keeps_the_verify_result_in_the_termination_message(monkeypatch, tmp_path, capsys):
    """The Pod status keeps the result line after the node drops the container log.

    On December 12 the nodes no longer served the logs of 5 finished shards of a 32-shard
    reader, although their Pods remained. Kubernetes copies the termination message file into
    the Pod status, which lasts as long as the Pod.
    """
    message = tmp_path / "termination-log"
    message.write_text("")
    monkeypatch.setattr(mirror, "TERMINATION_MESSAGE", message)
    result = {"verified_files": 3, "shard": "1/4", "source_access": False, "writes": 0}
    _verify_cli(monkeypatch, result)
    line = json.dumps(result)
    assert capsys.readouterr().out == line + "\n"
    assert message.read_text() == line + "\n"


def test_cli_writes_no_termination_message_outside_kubernetes(monkeypatch, tmp_path, capsys):
    """A reader run outside a Pod has no termination message file and creates none."""
    message = tmp_path / "absent" / "termination-log"
    monkeypatch.setattr(mirror, "TERMINATION_MESSAGE", message)
    _verify_cli(monkeypatch, {"verified_files": 1})
    assert capsys.readouterr().out == '{"verified_files": 1}\n'
    assert not message.parent.exists()


def test_cli_passes_when_the_termination_message_cannot_be_written(
    monkeypatch, tmp_path, capsys
):
    """The verified result still prints and the shard passes if the file write fails."""
    message = tmp_path / "termination-log"
    message.mkdir()
    monkeypatch.setattr(mirror, "TERMINATION_MESSAGE", message)
    _verify_cli(monkeypatch, {"verified_files": 2})
    captured = capsys.readouterr()
    assert captured.out == '{"verified_files": 2}\n'
    assert "termination message" in captured.err


@pytest.mark.parametrize(
    ("action", "count", "index"),
    [("verify", "4", None), ("verify", "4", "4"), ("verify", "0", "0"), ("copy", "4", "1")],
)
def test_cli_rejects_a_shard_without_a_valid_completion_index(
    monkeypatch, action, count, index
):
    """The CLI exits 2 unless a sharded verify has a count of 2 or more and a valid index."""
    if index is None:
        monkeypatch.delenv("JOB_COMPLETION_INDEX", raising=False)
    else:
        monkeypatch.setenv("JOB_COMPLETION_INDEX", index)
    monkeypatch.setattr(sys, "argv", ["mirror", action, "--shard-count", count])
    with pytest.raises(SystemExit, match="2"):
        mirror.main()


def test_east_reader_job_runs_one_pod_for_each_shard():
    """Each shard Pod retries alone, so a failure repeats only its share of the 8.9 TB.

    Probes on December 10 read the East claim at 68 to 74 MB/s with 32 readers, so the full
    readback takes about 25 to 37 hours. Four Pods with 8 checkers each give 32 readers.
    """
    job = yaml.safe_load(READER.read_text())["spec"]
    (container,) = job["template"]["spec"]["containers"]
    command = container["command"]
    assert command[:5] == [
        "python3",
        "-B",
        "/opt/ihv/shared_media_mirror.py",
        "verify",
        "--shard-count",
    ]
    count = int(command[5])
    assert job["completionMode"] == "Indexed"
    assert job["completions"] == count == 32
    assert job["parallelism"] == 4
    assert job["backoffLimitPerIndex"] == 3
    assert "backoffLimit" not in job
    assert job["activeDeadlineSeconds"] == 48 * 3600
    assert job["podFailurePolicy"] == {
        "rules": [
            {
                "action": "Ignore",
                "onPodConditions": [{"type": "DisruptionTarget", "status": "True"}],
            }
        ]
    }
