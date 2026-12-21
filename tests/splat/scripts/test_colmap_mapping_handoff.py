"""Stop the COLMAP mapper at its budget and hand off its best snapshot to a later attempt."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

from splat.scripts import colmap_mapping_handoff as handoff
from splat.scripts.colmap_checkpoint_files import digest

MODEL = ("cameras.bin", "images.bin", "points3D.bin")

# The fake mapper writes one snapshot per argument, each with that many images, then waits.
MAPPER = """
import os, sys, time
root = sys.argv[1]
for index, count in enumerate(sys.argv[2:]):
    path = os.path.join(root, f"{index:010d}")
    os.makedirs(path)
    for name in ("cameras.bin", "points3D.bin"):
        open(os.path.join(path, name), "wb").write(b"model")
    open(os.path.join(path, "images.bin"), "wb").write(b"i" * int(count))
    os.utime(path, (1000 + index, 1000 + index))
time.sleep(60)
"""


def _snapshot(root: Path, name: str, images: int, age: int, files=MODEL) -> Path:
    """Write one snapshot whose images file has ``images`` bytes and a fixed age."""
    path = root / name
    path.mkdir(parents=True)
    for file in files:
        (path / file).write_bytes(b"i" * images if file == "images.bin" else b"model")
    os.utime(path, (age, age))
    return path


def _count(model: Path) -> int | None:
    """Stand in for model_analyzer: the images file size, or None for a damaged model."""
    images = model / "images.bin"
    if not images.is_file() or (model / "damaged").exists():
        return None
    return images.stat().st_size


def _mapper(snapshots: Path, *counts: int) -> list[str]:
    """Return the command of a fake mapper that writes snapshots, then runs past its budget."""
    return [sys.executable, "-c", MAPPER, str(snapshots), *map(str, counts)]


def test_model_analyzer_line_gives_the_registered_images(monkeypatch, tmp_path):
    """Read the count from the glog line of COLMAP 4 and refuse a failed analysis."""
    line = "I20261221 09:00:00.000000 42 model.cc:120] Registered images: 247\n"
    results = iter(
        [
            subprocess.CompletedProcess([], 0, stdout="", stderr=line),
            subprocess.CompletedProcess([], 1, stdout="", stderr=line),
        ]
    )
    monkeypatch.setattr(handoff.subprocess, "run", lambda *a, **k: next(results))
    assert handoff.colmap_registered_images(tmp_path) == 247
    assert handoff.colmap_registered_images(tmp_path) is None


def test_prune_keeps_the_newest_snapshots_and_the_largest(tmp_path):
    """Delete old snapshots, but keep a large finished sub-model when a new one starts."""
    _snapshot(tmp_path, "a", images=10, age=100)
    _snapshot(tmp_path, "b", images=900, age=200)
    _snapshot(tmp_path, "c", images=20, age=300)
    _snapshot(tmp_path, "d", images=30, age=400)
    _snapshot(tmp_path, "e", images=40, age=500)
    removed = handoff.prune(tmp_path, keep=2)
    assert sorted(path.name for path in removed) == ["a", "c"]
    assert sorted(path.name for path in tmp_path.iterdir()) == ["b", "d", "e"]
    assert handoff.prune(tmp_path, keep=3) == []


def test_best_snapshot_skips_incomplete_and_damaged_models(tmp_path):
    """Take the most registered images among complete models that the analyzer reads."""
    _snapshot(tmp_path, "partial", images=500, age=100, files=("cameras.bin", "images.bin"))
    _snapshot(tmp_path, "extra", images=400, age=150, files=(*MODEL, "project.ini"))
    damaged = _snapshot(tmp_path, "damaged", images=300, age=200)
    (damaged / "damaged").mkdir()
    _snapshot(tmp_path, "good", images=120, age=300)
    _snapshot(tmp_path, "newest", images=120, age=400)
    best = handoff.best_snapshot(tmp_path, _count)
    assert best == (tmp_path / "newest", 120)
    assert handoff.best_snapshot(tmp_path / "missing", _count) is None


def test_mapper_that_ends_in_time_keeps_its_status(tmp_path):
    """Return the mapper's own status and publish nothing when it ends before the timeout."""
    status = handoff.run(
        [sys.executable, "-c", "raise SystemExit(0)"],
        timeout=30,
        snapshot_root=tmp_path / "snapshots",
        handoff=tmp_path / "handoff",
        analyze=_count,
    )
    assert status == 0
    assert not (tmp_path / "handoff").exists()
    killed = handoff.run(
        [sys.executable, "-c", "import os, signal; os.kill(os.getpid(), signal.SIGKILL)"],
        timeout=30,
        snapshot_root=tmp_path / "snapshots",
        handoff=tmp_path / "handoff",
        analyze=_count,
    )
    assert killed == 137


def test_timeout_publishes_the_best_snapshot_and_resume_finds_it(tmp_path, capsys):
    """Stop the mapper at its budget, copy its best model with hashes, and exit 4."""
    snapshots, root = tmp_path / "snapshots", tmp_path / "handoff"
    started = time.monotonic()
    status = handoff.run(
        _mapper(snapshots, 50, 80, 70),
        timeout=3,
        snapshot_root=snapshots,
        handoff=root,
        poll_seconds=0.2,
        grace_seconds=5,
        analyze=_count,
    )
    assert status == handoff.HANDOFF_EXIT
    assert time.monotonic() - started < 20
    model = root / "attempt-1"
    receipt = json.loads((model / "handoff.json").read_text())
    assert receipt["status"] == handoff.HANDOFF_STATUS
    assert receipt["registered_images"] == 80
    assert receipt["snapshot"] == "0000000001"
    assert receipt["input_registered_images"] == 0
    assert receipt["mapper_timeout_seconds"] == 3
    assert set(receipt["files"]) == set(MODEL)
    for name, file in receipt["files"].items():
        assert digest(model / name) == file["sha256"]
        assert (model / name).read_bytes() == (snapshots / "0000000001" / name).read_bytes()
    assert sorted(path.name for path in root.iterdir()) == ["attempt-1"]
    assert "MAPPING_HANDOFF" in capsys.readouterr().out
    assert handoff.resume(root) == model


def test_handoff_needs_progress_over_its_input(tmp_path):
    """Refuse a handoff that registers no more images than the model the mapper resumed."""
    snapshots, root = tmp_path / "snapshots", tmp_path / "handoff"
    previous = _snapshot(tmp_path, "previous", images=80, age=100)
    with pytest.raises(RuntimeError, match="not more than the 80"):
        handoff.run(
            _mapper(snapshots, 60, 80),
            timeout=2,
            snapshot_root=snapshots,
            handoff=root,
            input_model=previous,
            poll_seconds=0.2,
            grace_seconds=5,
            analyze=_count,
        )
    assert not root.exists() or not any(root.iterdir())


def test_later_handoffs_take_new_attempt_folders(tmp_path):
    """Number each handoff after every attempt name, and resume the newest published one.

    An empty ``attempt-N`` folder is the claim of a publish that stopped on CephFS.
    """
    root = tmp_path / "handoff"
    first = handoff.publish(
        _snapshot(tmp_path, "s1", 10, 100), 10, root, {"input_model": None}
    )
    second = handoff.publish(
        _snapshot(tmp_path, "s2", 20, 200), 20, root, {"input_model": None}
    )
    (root / ".attempt-3.partial").mkdir()
    assert (first.name, second.name) == ("attempt-1", "attempt-2")
    assert handoff.resume(root) == second
    third = handoff.publish(_snapshot(tmp_path, "s3", 30, 300), 30, root, {})
    assert third.name == "attempt-3"
    (root / "attempt-4").mkdir()
    assert handoff.resume(root) == third
    fifth = handoff.publish(_snapshot(tmp_path, "s4", 40, 400), 40, root, {})
    assert fifth.name == "attempt-5"
    assert handoff.resume(root) == fifth


def test_resume_rejects_a_changed_handoff(tmp_path):
    """Check every file hash of the newest handoff before a mapper reads it."""
    root = tmp_path / "handoff"
    assert handoff.resume(root) is None
    model = handoff.publish(_snapshot(tmp_path, "s1", 10, 100), 10, root, {})
    (model / "points3D.bin").write_bytes(b"changed")
    with pytest.raises(ValueError, match="does not match handoff.json"):
        handoff.resume(root)


def test_command_line_resume_and_run_arguments(tmp_path, capsys):
    """Print nothing without a handoff, the path with one, and require a mapper command."""
    root = tmp_path / "handoff"
    assert handoff.main(["resume", "--handoff", str(root)]) == 0
    assert capsys.readouterr().out == ""
    model = handoff.publish(_snapshot(tmp_path, "s1", 10, 100), 10, root, {})
    assert handoff.main(["resume", "--handoff", str(root)]) == 0
    assert capsys.readouterr().out == f"{model}\n"
    arguments = ["run", "--timeout", "5", "--snapshots", "s", "--handoff", str(root)]
    with pytest.raises(SystemExit):
        handoff.main(arguments)
    with pytest.raises(SystemExit):
        handoff.main([*arguments[:2], "0", *arguments[3:], "--", "colmap"])
