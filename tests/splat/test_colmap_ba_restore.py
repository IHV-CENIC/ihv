"""Check CPU restore, calibration, and publication through the bundle output worker."""

from hashlib import sha256
import json
from pathlib import Path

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
    source, compute, _, expected = inputs(tmp_path)
    fake_converter(monkeypatch)
    rename = colmap_ba_restore.rename_new_path

    def interrupt(staged, destination):
        if destination.name == "result.json":
            raise KeyboardInterrupt
        rename(staged, destination)

    with monkeypatch.context() as injection:
        injection.setattr(colmap_ba_restore, "rename_new_path", interrupt)
        with pytest.raises(KeyboardInterrupt):
            restore_and_publish(source, compute, expected, tmp_path)
    inode = (compute / "restored-model").stat().st_ino
    assert not (compute / "result.json").exists()
    restore_and_publish(source, compute, expected, tmp_path)
    assert (compute / "restored-model").stat().st_ino == inode
    assert (compute / "result.json").is_file()


def test_conflicting_existing_receipt_is_preserved_before_other_publication(
    tmp_path, monkeypatch
):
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
    source, compute, _, expected = inputs(tmp_path)
    fake_converter(monkeypatch)
    rename = colmap_ba_restore.rename_new_path
    events = []

    def observe_rename(staged, destination):
        rename(staged, destination)
        events.append(destination.name)

    monkeypatch.setattr(colmap_ba_restore, "rename_new_path", observe_rename)
    monkeypatch.setattr(
        colmap_ba_restore, "sync_directory", lambda path: events.append(path), raising=False
    )
    restore_and_publish(source, compute, expected, tmp_path)

    assert events[-3:] == [compute, "result.json", compute]
