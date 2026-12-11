"""Check CPU restore, calibration, and publication through the bundle output worker."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
from threading import Barrier

import pytest

from splat.scripts import colmap_ba_restore
from splat.scripts.colmap_ba_restore import restore_and_publish
from splat.scripts.colmap_model_delta import create_checkpoint


CAMERA = "1 PINHOLE 1280 1280 448 448 640 640"
NAMES = ("cameras.bin", "images.bin", "points3D.bin")
OUTPUTS = ("restored-model", "camera-centers.json", "checkpoint-receipt.json", "result.json")


def proofs(root):
    return {
        child.name: {
            "sha256": sha256(child.read_bytes()).hexdigest(),
            "bytes": child.stat().st_size,
        }
        for child in root.iterdir()
    }


def inputs(tmp_path):
    source, compute, solved = (tmp_path / name for name in ("source", "compute", "solved"))
    base = source / "model"
    base.mkdir(parents=True)
    solved.mkdir()
    for name in NAMES:
        (base / name).write_bytes(name.encode())
        (solved / name).write_bytes(b"changed " + name.encode())
    ready = {
        "status": "native_4_2_pinhole_ba_input_qualified",
        "camera_models": [CAMERA.split()],
        "models": proofs(base),
    }
    (source / "ready.json").write_text(json.dumps(ready))
    create_checkpoint(base, solved, compute / "checkpoint")
    result = {
        "status": "native_ba_finished_exact_delta_published_cpu_restore_pending",
        "inputs": ready["models"],
        "publication": proofs(compute / "checkpoint"),
        "command": ["colmap", "bundle_adjuster"],
        "backend": "CASPAR",
    }
    (compute / "compute-result.json").write_text(json.dumps(result))
    expected = tmp_path / "expected.json"
    expected.write_text(
        json.dumps(
            [
                {
                    "name": f"{i}.jpg",
                    "source_id": "f",
                    "physical_capture_id": str(i),
                    "split": split,
                }
                for i, split in enumerate(("train", "train", "eval"), 1)
            ]
        )
    )
    return source, compute, solved, expected


def fake_converter(monkeypatch, *, camera=CAMERA, points=100):
    def convert(command, *, check):
        assert check and command[:2] == ["colmap", "model_converter"]
        assert command[-2:] == ["--output_type", "TXT"]
        model = Path(command[command.index("--input_path") + 1])
        text = Path(command[command.index("--output_path") + 1])
        assert (model / "images.bin").read_bytes() == b"changed images.bin"
        (text / "cameras.txt").write_text(camera + "\n")
        (text / "images.txt").write_text(
            "".join(f"{i} 1 0 0 0 -{i} 0 0 1 {i}.jpg\n\n" for i in range(1, 4))
        )
        (text / "points3D.txt").write_text(
            "".join(f"{i} {i} 1 2 128 128 128 0.5 1 0 2 0\n" for i in range(1, points + 1))
        )

    monkeypatch.setattr(colmap_ba_restore.subprocess, "run", convert)


def test_restore_publishes_archived_outputs_and_full_result(tmp_path, monkeypatch):
    """Publish the restored model, receipts, and full result, and return the same on rerun."""
    source, compute, solved, expected = inputs(tmp_path)
    fake_converter(monkeypatch)

    summary = restore_and_publish(source, compute, expected, tmp_path)

    assert summary["status"] == "native_ba_restored_and_registration_screen_passed"
    assert summary["backend"] == "CASPAR"
    assert summary["maximum_fixed_calibration_difference"] == 0.0
    assert "publication" not in summary and "camera_screen" not in summary
    result = json.loads((compute / "result.json").read_text())
    assert result["models"] == proofs(solved) == proofs(compute / "restored-model")
    assert result["camera_screen"]["status"] == "registration_screen_passed"
    assert (compute / "checkpoint-receipt.json").read_bytes() == (
        compute / "checkpoint" / "ready.json"
    ).read_bytes()
    assert json.loads((compute / "camera-centers.json").read_text())["1.jpg"] == [1, 0, 0]
    assert restore_and_publish(source, compute, expected, tmp_path) == summary


@pytest.mark.parametrize(
    "failure, match",
    [
        ("camera", "Fixed calibration"),
        ("registration", "insufficient_triangulated_points"),
        ("source", "SHA-256"),
        ("patch", "SHA-256"),
    ],
)
def test_restore_holds_unverified_output(tmp_path, monkeypatch, failure, match):
    """Publish no output when calibration, registration, source, or patch checks fail."""
    source, compute, _, expected = inputs(tmp_path)
    if failure == "source":
        (source / "model" / "images.bin").write_bytes(b"changed")
    if failure == "patch":
        (compute / "checkpoint" / "images.bin.patch").write_bytes(b"changed")
    fake_converter(
        monkeypatch,
        camera=CAMERA.replace("448", "449") if failure == "camera" else CAMERA,
        points=4 if failure == "registration" else 100,
    )
    with pytest.raises(ValueError, match=match):
        restore_and_publish(source, compute, expected, tmp_path)
    assert all(not (compute / name).exists() for name in OUTPUTS)


def test_interrupted_publication_reuses_exact_files_without_replacing_them(
    tmp_path, monkeypatch
):
    """Resume an interrupted publication by reusing the files already linked."""
    source, compute, _, expected = inputs(tmp_path)
    fake_converter(monkeypatch)
    link = colmap_ba_restore.os.link

    def interrupt(staged, destination, **kwargs):
        if destination.name == "result.json":
            raise KeyboardInterrupt
        link(staged, destination, **kwargs)

    with monkeypatch.context() as injection:
        injection.setattr(colmap_ba_restore.os, "link", interrupt)
        with pytest.raises(KeyboardInterrupt):
            restore_and_publish(source, compute, expected, tmp_path)
    inode = (compute / "restored-model").stat().st_ino
    assert not (compute / "result.json").exists()
    restore_and_publish(source, compute, expected, tmp_path)
    assert (compute / "restored-model").stat().st_ino == inode
    assert (compute / "result.json").is_file()


def test_retry_completes_a_partially_published_model_without_replacing_bytes(
    tmp_path, monkeypatch
):
    """Complete a partly published model on retry and keep the files already linked."""
    source, compute, solved, expected = inputs(tmp_path)
    fake_converter(monkeypatch)
    target = compute / "restored-model"
    checkpoint = compute / "checkpoint-receipt.json"
    link = colmap_ba_restore.os.link

    def interrupt(staged, destination, **kwargs):
        if destination.parent == target and destination.name == "images.bin":
            raise KeyboardInterrupt
        link(staged, destination, **kwargs)

    with monkeypatch.context() as injection:
        injection.setattr(colmap_ba_restore.os, "link", interrupt)
        with pytest.raises(KeyboardInterrupt):
            restore_and_publish(source, compute, expected, tmp_path)

    assert checkpoint.read_bytes() == (compute / "checkpoint" / "ready.json").read_bytes()
    assert not (compute / "result.json").exists()
    assert {item.name for item in target.iterdir()} == {"cameras.bin"}
    existing = target / "cameras.bin"
    inode = existing.stat().st_ino

    restore_and_publish(source, compute, expected, tmp_path)

    assert existing.stat().st_ino == inode
    assert proofs(target) == proofs(solved)
    assert json.loads((compute / "result.json").read_text())["models"] == proofs(solved)


def test_identical_restores_reuse_concurrently_created_model(tmp_path, monkeypatch):
    """Let two identical restores share a model directory that both try to create."""
    source, compute, solved, expected = inputs(tmp_path)
    fake_converter(monkeypatch)
    target = compute / "restored-model"
    rendezvous = Barrier(2, timeout=10)
    mkdir = Path.mkdir

    def collide(path, *args, **kwargs):
        if path == target:
            rendezvous.wait()
        mkdir(path, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", collide)
    with ThreadPoolExecutor(max_workers=2) as workers:
        first = workers.submit(restore_and_publish, source, compute, expected, tmp_path)
        second = workers.submit(restore_and_publish, source, compute, expected, tmp_path)
        assert first.result() == second.result()

    assert proofs(target) == proofs(solved)


def test_retry_handles_other_publisher_unlinking_its_staging_file(tmp_path, monkeypatch):
    """Accept a matching published file when another publisher unlinks its staging link."""
    source, compute, solved, expected = inputs(tmp_path)
    fake_converter(monkeypatch)
    summary = restore_and_publish(source, compute, expected, tmp_path)
    target = compute / "restored-model" / "images.bin"
    inode = target.stat().st_ino
    staged = tmp_path / "another-publisher-staged-image"
    os.link(target, staged)
    pread = os.pread

    def unlink_while_reading(descriptor, size, offset):
        if os.fstat(descriptor).st_ino == inode and staged.exists():
            staged.unlink()
        return pread(descriptor, size, offset)

    monkeypatch.setattr(os, "pread", unlink_while_reading)
    assert restore_and_publish(source, compute, expected, tmp_path) == summary

    assert not staged.exists()
    assert target.stat().st_ino == inode
    assert proofs(target.parent) == proofs(solved)


@pytest.mark.parametrize("name", ["restored-model", "camera-centers.json"])
def test_retry_rejects_missing_output_after_completion(tmp_path, monkeypatch, name):
    """Fail a rerun when a completed output is missing, and keep the archived result."""
    source, compute, _, expected = inputs(tmp_path)
    fake_converter(monkeypatch)
    restore_and_publish(source, compute, expected, tmp_path)
    result = compute / "result.json"
    original = result.read_bytes()
    missing = compute / name
    if missing.is_dir():
        shutil.rmtree(missing)
    else:
        missing.unlink()

    with pytest.raises(FileNotFoundError, match=name):
        restore_and_publish(source, compute, expected, tmp_path)

    assert not missing.exists()
    assert result.read_bytes() == original


@pytest.mark.parametrize("bound", [False, True])
def test_retry_preserves_model_that_cannot_be_reused(tmp_path, monkeypatch, bound):
    """Keep an existing model that is unbound or holds other bytes, and publish no result."""
    source, compute, _, expected = inputs(tmp_path)
    fake_converter(monkeypatch)
    model = compute / "restored-model"
    model.mkdir()
    checkpoint = compute / "checkpoint-receipt.json"
    if bound:
        checkpoint.write_bytes((compute / "checkpoint" / "ready.json").read_bytes())
        (model / "images.bin").write_bytes(b"previous bytes")
    before = proofs(model)

    with pytest.raises(FileExistsError):
        restore_and_publish(source, compute, expected, tmp_path)

    assert proofs(model) == before
    assert checkpoint.exists() == bound
    assert not (compute / "result.json").exists()


def test_conflicting_existing_receipt_is_preserved_before_other_publication(
    tmp_path, monkeypatch
):
    """Stop before any publication when a different checkpoint receipt already exists."""
    source, compute, _, expected = inputs(tmp_path)
    fake_converter(monkeypatch)
    existing = compute / "checkpoint-receipt.json"
    existing.write_bytes(b"previous receipt")

    with pytest.raises(FileExistsError):
        restore_and_publish(source, compute, expected, tmp_path)
    assert existing.read_bytes() == b"previous receipt"
    assert not (compute / "restored-model").exists()
    assert not (compute / "result.json").exists()


def test_restore_syncs_compute_directory_before_and_after_result(tmp_path, monkeypatch):
    """Sync each published output to disk before linking the result, then sync after it."""
    source, compute, _, expected = inputs(tmp_path)
    fake_converter(monkeypatch)
    link = colmap_ba_restore.os.link
    events = []

    def observe_link(staged, destination, **kwargs):
        link(staged, destination, **kwargs)
        events.append(destination.name)

    monkeypatch.setattr(colmap_ba_restore.os, "link", observe_link)
    monkeypatch.setattr(
        colmap_ba_restore, "sync_directory", lambda path: events.append(path), raising=False
    )
    restore_and_publish(source, compute, expected, tmp_path)

    assert events[:2] == ["checkpoint-receipt.json", compute]
    assert events[-5:-3] == [compute / "restored-model", "camera-centers.json"]
    assert events[-3:] == [compute, "result.json", compute]
