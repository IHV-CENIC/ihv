"""Behavior checks for complete, fixed-inventory archive readback batches."""

import copy
import hashlib
import os
from pathlib import Path

import pytest

from storage.scripts.chirpstack_readback.archive_readback import (
    capture_inventory,
    plan_batches,
    qualify_readback,
    verify_batch,
)


def _archive(root: Path) -> Path:
    for database in ("chirpstack", "chirpstack_integration", "chirpstack_state"):
        folder = root / database
        folder.mkdir()
        for index in range(2):
            data = (database + str(index)).encode()
            file = folder / f"backup-{index}.age"
            file.write_bytes(data)
            file.with_suffix(".age.sha256").write_text(
                f"{hashlib.sha256(data).hexdigest()}  {file.name}\n"
            )
    return root


def test_batches_cover_the_frozen_inventory_once_with_a_byte_limit(tmp_path: Path) -> None:
    """Split the frozen inventory into byte-limited batches that verify each file once."""
    root = _archive(tmp_path)
    inventory = capture_inventory(root)
    plan = plan_batches(inventory, max_bytes=50)
    assert len(plan["batches"]) > 1
    assert all(batch["total_bytes"] <= 50 for batch in plan["batches"])
    receipts = [verify_batch(root, plan, i) for i in range(len(plan["batches"]))]
    result = qualify_readback(plan, receipts, capture_inventory(root))
    assert result["qualified"] is True
    assert result["files"] == 6
    assert result["bytes"] == sum(f["size"] for f in inventory["files"])
    assert sum(len(r["files"]) for r in receipts) == 6


@pytest.mark.parametrize("fault", ["missing", "orphan", "symlink", "filename", "extra"])
def test_inventory_rejects_incomplete_or_unsafe_archives(tmp_path: Path, fault: str) -> None:
    """Refuse an inventory with an unpaired file, a symlink, a bad sidecar name, or extras."""
    root = _archive(tmp_path)
    file = root / "chirpstack/backup-0.age"
    sidecar = file.with_suffix(".age.sha256")
    if fault == "missing":
        sidecar.unlink()
    elif fault == "orphan":
        file.unlink()
    elif fault == "symlink":
        sidecar.unlink()
        sidecar.symlink_to(root / "chirpstack/backup-1.age.sha256")
    elif fault == "filename":
        sidecar.write_text("a" * 64 + "  ../backup-0.age\n")
    else:
        (root / "partial.dump.part").write_text("unfinished")
    with pytest.raises(ValueError):
        capture_inventory(root)


def test_empty_inventory_and_oversize_files_fail_closed(tmp_path: Path) -> None:
    """Refuse an empty archive and a byte limit that is zero or smaller than one file."""
    with pytest.raises(ValueError):
        capture_inventory(tmp_path)
    inventory = capture_inventory(_archive(tmp_path))
    with pytest.raises(ValueError):
        plan_batches(inventory, max_bytes=1)
    with pytest.raises(ValueError):
        plan_batches(inventory, max_bytes=0)


@pytest.mark.parametrize("fault", ["ciphertext", "sidecar", "removed", "symlink"])
def test_batch_rejects_changed_or_missing_frozen_files(tmp_path: Path, fault: str) -> None:
    """Fail a batch when a frozen file or sidecar changes, goes missing, or is a symlink."""
    root = _archive(tmp_path)
    plan = plan_batches(capture_inventory(root), max_bytes=500)
    file = root / "chirpstack/backup-0.age"
    if fault == "ciphertext":
        file.write_bytes(b"corrupt")
    elif fault == "sidecar":
        file.with_suffix(".age.sha256").write_text("b" * 64 + "  backup-0.age\n")
    elif fault == "removed":
        file.unlink()
    else:
        file.unlink()
        file.symlink_to(root / "chirpstack/backup-1.age")
    with pytest.raises((ValueError, FileNotFoundError)):
        verify_batch(root, plan, 0)


@pytest.mark.parametrize("fault", ["partial", "duplicate", "plan", "hash", "bytes", "index"])
def test_full_qualification_rejects_incomplete_or_mixed_receipts(
    tmp_path: Path, fault: str
) -> None:
    """Refuse qualification when a receipt is missing, repeated, or differs from its batch."""
    root = _archive(tmp_path)
    plan = plan_batches(capture_inventory(root), max_bytes=50)
    receipts = [verify_batch(root, plan, i) for i in range(len(plan["batches"]))]
    if fault == "partial":
        receipts.pop()
    elif fault == "duplicate":
        receipts.append(copy.deepcopy(receipts[0]))
    elif fault == "plan":
        receipts[0]["plan_id"] = "a" * 64
    elif fault == "hash":
        receipts[0]["files"][0]["sha256"] = "b" * 64
    elif fault == "bytes":
        receipts[0]["files"][0]["size"] += 1
    else:
        receipts[0]["batch_index"] = len(plan["batches"])
    with pytest.raises(ValueError):
        qualify_readback(plan, receipts, capture_inventory(root))


def test_final_inventory_must_match_the_complete_starting_inventory(tmp_path: Path) -> None:
    """Refuse qualification when the final inventory differs from the starting inventory."""
    root = _archive(tmp_path)
    plan = plan_batches(capture_inventory(root), max_bytes=500)
    receipts = [verify_batch(root, plan, 0)]
    file = root / "chirpstack/new.age"
    file.write_bytes(b"new")
    file.with_suffix(".age.sha256").write_text(
        f"{hashlib.sha256(b'new').hexdigest()}  {file.name}\n"
    )
    with pytest.raises(ValueError):
        qualify_readback(plan, receipts, capture_inventory(root))


def test_tampered_plan_or_invalid_batch_never_qualifies(tmp_path: Path) -> None:
    """Refuse a negative batch index and a plan whose batch paths were changed."""
    root = _archive(tmp_path)
    plan = plan_batches(capture_inventory(root), max_bytes=50)
    with pytest.raises(ValueError):
        verify_batch(root, plan, -1)
    plan["batches"][0]["paths"] = ["../outside.age"]
    with pytest.raises(ValueError):
        verify_batch(root, plan, 0)


def test_same_size_corruption_with_restored_times_still_fails_checksum(tmp_path: Path) -> None:
    """Detect same-size corruption by checksum even when the file times are restored."""
    root = _archive(tmp_path)
    plan = plan_batches(capture_inventory(root), max_bytes=500)
    file = root / "chirpstack/backup-0.age"
    before = file.stat()
    file.write_bytes(b"x" * before.st_size)
    os.utime(file, ns=(before.st_atime_ns, before.st_mtime_ns))
    with pytest.raises(ValueError, match="checksum does not match"):
        verify_batch(root, plan, 0)


def test_empty_copy_staging_directories_are_recorded_without_skipping_data(
    tmp_path: Path,
) -> None:
    """Record empty staging directories and refuse a staging directory that holds data."""
    root = _archive(tmp_path)
    staging = root / "chirpstack/.incoming"
    staging.mkdir()
    inventory = capture_inventory(root)
    assert inventory["empty_staging_directories"] == ["chirpstack/.incoming"]
    plan = plan_batches(inventory, max_bytes=500)
    receipt = verify_batch(root, plan, 0)
    assert qualify_readback(plan, [receipt], capture_inventory(root))["files"] == 6
    (staging / "unfinished.part").write_text("partial")
    with pytest.raises(ValueError):
        capture_inventory(root)


def test_cli_round_trip_qualifies_every_batch(tmp_path: Path) -> None:
    """Qualify the full archive through the inventory, plan, verify, and qualify commands."""
    import json
    import subprocess
    import sys

    root = tmp_path / "archive"
    root.mkdir()
    _archive(root)
    script = (
        Path(__file__).parents[4] / "storage/scripts/chirpstack_readback/archive_readback.py"
    )

    def run(*args: str) -> dict:
        result = subprocess.run(
            [sys.executable, str(script), *args], capture_output=True, text=True, check=True
        )
        return json.loads(result.stdout)

    inventory_file = tmp_path / "inventory.json"
    inventory_file.write_text(json.dumps(run("inventory", "--root", str(root))))
    plan = run("plan", "--inventory", str(inventory_file), "--max-bytes", "50")
    plan_file = tmp_path / "plan.json"
    plan_file.write_text(json.dumps(plan))
    receipts = []
    for index in range(len(plan["batches"])):
        receipt = run(
            "verify", "--root", str(root), "--plan", str(plan_file), "--batch", str(index)
        )
        file = tmp_path / f"receipt-{index}.json"
        file.write_text(json.dumps(receipt))
        receipts.append(str(file))
    final = tmp_path / "final.json"
    final.write_text(json.dumps(run("inventory", "--root", str(root))))
    result = run(
        "qualify",
        "--plan",
        str(plan_file),
        "--final-inventory",
        str(final),
        "--receipts",
        *receipts,
    )
    assert result["qualified"] is True
    assert result["files"] == 6


def test_runner_preserves_an_existing_evidence_directory(tmp_path: Path) -> None:
    """Refuse to reuse an existing evidence directory and leave its files intact."""
    from storage.scripts.chirpstack_readback.readback_chirpstack_east import run_readback

    sentinel = tmp_path / "original.log"
    sentinel.write_text("keep")
    with pytest.raises(FileExistsError):
        run_readback("nautilus", tmp_path)
    assert sentinel.read_text() == "keep"


def test_reader_checks_packaged_source_before_accessing_archive(tmp_path, capsys) -> None:
    """Reject an unexpected code checksum before reading the archive directory."""
    from storage.scripts.chirpstack_readback.archive_readback import main

    with pytest.raises(SystemExit, match="2"):
        main(["--expected-code-sha256", "0" * 64, "inventory", "--root", str(tmp_path)])
    assert "Readback image code differs from the reviewed source" in capsys.readouterr().err


def test_runner_rejects_unbounded_parallelism_before_cluster_access(tmp_path: Path) -> None:
    """Reject parallelism above two before creating evidence or accessing the cluster."""
    from storage.scripts.chirpstack_readback.readback_chirpstack_east import run_readback

    output = tmp_path / "new-evidence"
    with pytest.raises(ValueError):
        run_readback("nautilus", output, parallelism=3)
    assert not output.exists()


def test_each_database_group_requires_a_complete_pair(tmp_path: Path) -> None:
    """Refuse an inventory when any database directory has no checksum pair."""
    root = _archive(tmp_path)
    for file in (root / "chirpstack_integration").iterdir():
        file.unlink()
    with pytest.raises(ValueError):
        capture_inventory(root)


def test_runner_stops_submitting_jobs_when_a_native_job_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Fill the two starting slots, then start no further batch Job once it sees a failure."""
    from concurrent.futures import Future

    from storage.scripts.chirpstack_readback import readback_chirpstack_east as runner

    root = tmp_path / "archive"
    root.mkdir()
    inventory = capture_inventory(_archive(root))
    started = []

    class Cluster:
        def __init__(self, *args, **kwargs):
            pass

        def api(self, args):
            return {"metadata": {"uid": "original"}, "spec": {}}

        def configmap(self, plan_path):
            assert plan_path.name == "plan.json"
            return "fixed-input"

        def job(self, template, name, configmap, *, index=0, inventory=False):
            if inventory:
                return inventory_data
            started.append(index)
            if index == 0:
                raise RuntimeError("Native API call failed after Job creation")
            return {}

    class CompletedExecutor:
        """Expose completed failures before the coordinator can replenish its slots."""

        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def submit(self, function, *args, **kwargs):
            future = Future()
            try:
                future.set_result(function(*args, **kwargs))
            except BaseException as error:
                future.set_exception(error)
            return future

    inventory_data = inventory
    monkeypatch.setattr(runner, "_Cluster", Cluster)
    monkeypatch.setattr(runner, "ThreadPoolExecutor", CompletedExecutor)
    with pytest.raises(RuntimeError, match="after Job creation"):
        runner.run_readback("nautilus", tmp_path / "evidence", max_bytes=25)
    assert started == [0, 1]
