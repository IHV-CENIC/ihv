"""Verify the native COLMAP model delta on the archived wire format."""

from hashlib import sha256
import json
from pathlib import Path
import struct

import pytest

from splat.scripts import colmap_model_delta
from splat.scripts.colmap_model_delta import create_checkpoint, restore_checkpoint


MODELS = {
    "cameras.bin": b"camera" * 1000,
    "images.bin": b"image",
    "points3D.bin": b"point",
    "rigs.bin": b"rig",
    "frames.bin": b"frame",
}


def write_model(directory: Path, files: dict[str, bytes]) -> None:
    directory.mkdir()
    for name, content in files.items():
        (directory / name).write_bytes(content)


def test_create_and_restore_preserve_archived_bytes_and_receipt(tmp_path):
    """Write the archived patch format and restore the model byte for byte, base unchanged."""
    base, model, package, restored = (
        tmp_path / name for name in ("base", "model", "pkg", "out")
    )
    before = {**MODELS, "images.bin": b"x" * (2**23 + 4098)}
    after = {
        **before,
        "cameras.bin": before["cameras.bin"][:2021],
        "images.bin": before["images.bin"][: 2**23 - 1] + b"new" + b"y" * 4104,
        "points3D.bin": b"",
    }
    write_model(base, before)
    write_model(model, after)

    receipt = create_checkpoint(base, model, package)
    header = b"IHV-MODEL-DELTA-1\n"
    assert receipt["format"] == "native-model-delta-v1"
    assert receipt["block_bytes"] == 4096
    assert (package / "points3D.bin.patch").read_bytes() == header
    assert (package / "frames.bin.patch").read_bytes() == header
    assert (package / "cameras.bin.patch").read_bytes() == (
        header + struct.pack("<QI", 0, 2021) + after["cameras.bin"]
    )
    assert receipt == json.loads((package / "ready.json").read_text())
    proof = restore_checkpoint(base, package, restored)
    assert proof == {
        "status": "native_model_restored_byte_identically",
        "files": {
            name: {"sha256": sha256(content).hexdigest(), "bytes": len(content)}
            for name, content in after.items()
        },
    }
    assert {item.name: item.read_bytes() for item in restored.iterdir()} == after
    assert {item.name: item.read_bytes() for item in base.iterdir()} == before


@pytest.mark.parametrize(
    "corrupt", ["base", "patch", "structure", "missing-model", "growth", "sparse-growth"]
)
def test_restore_holds_unverified_checkpoint(tmp_path, corrupt):
    """Publish no restored model when the base, a patch, or the receipt fails to verify."""
    base, model, package, destination = (tmp_path / name for name in ("a", "b", "pkg", "out"))
    write_model(base, MODELS)
    write_model(model, {**MODELS, "images.bin": b"changed"})
    receipt = create_checkpoint(base, model, package)
    patch = package / "images.bin.patch"
    if corrupt == "base":
        (base / "images.bin").write_bytes(b"wrong")
    elif corrupt == "patch":
        patch.write_bytes(patch.read_bytes() + b"corrupt")
    else:
        if corrupt in {"structure", "sparse-growth"}:
            payload = b"IHV-MODEL-DELTA-1\n" + struct.pack("<QI", 100, 1) + b"x"
            patch.write_bytes(payload)
            receipt["files"]["images.bin"].update(
                patch_sha256=sha256(payload).hexdigest(), patch_bytes=len(payload)
            )
            if corrupt == "sparse-growth":
                receipt["files"]["images.bin"].update(bytes=101, changed_bytes=1)
        elif corrupt == "missing-model":
            del receipt["files"]["cameras.bin"]
        else:
            receipt["files"]["images.bin"]["bytes"] += 1
        receipt["patch_bytes"] = sum(
            entry["patch_bytes"] for entry in receipt["files"].values()
        )
        receipt["native_model_bytes"] = sum(
            entry["bytes"] for entry in receipt["files"].values()
        )
        (package / "ready.json").write_text(json.dumps(receipt))

    match = "Invalid model delta range" if corrupt == "sparse-growth" else None
    with pytest.raises(ValueError, match=match):
        restore_checkpoint(base, package, destination)
    assert not destination.exists()
    assert set(item.name for item in tmp_path.iterdir()) == {"a", "b", "pkg"}


def test_create_requires_regular_inputs_and_preserves_existing_destination(tmp_path):
    """Reject a symlinked model file and never replace an existing delta destination."""
    base, model, package = (tmp_path / name for name in ("a", "b", "pkg"))
    write_model(base, MODELS)
    write_model(model, MODELS)
    (model / "images.bin").unlink()
    (model / "images.bin").symlink_to(base / "images.bin")
    with pytest.raises(ValueError, match="regular"):
        create_checkpoint(base, model, package)
    assert not package.exists()

    package.mkdir()
    existing = package / "ready.json"
    existing.write_bytes(b"previous")
    with pytest.raises(FileExistsError):
        create_checkpoint(base, model, package)
    assert existing.read_bytes() == b"previous"


def test_interrupted_publish_retries_at_same_destination(tmp_path, monkeypatch):
    """Leave no package after an interrupted publish so a retry can use the same path."""
    base, model, package = (tmp_path / name for name in ("a", "b", "pkg"))
    write_model(base, MODELS)
    write_model(model, MODELS)

    def interrupt(*_):
        raise KeyboardInterrupt

    with monkeypatch.context() as injection:
        injection.setattr(colmap_model_delta, "rename_new_path", interrupt)
        with pytest.raises(KeyboardInterrupt):
            create_checkpoint(base, model, package)
    assert not package.exists()
    assert create_checkpoint(base, model, package)["files"].keys() == MODELS.keys()


def test_publish_loses_race_without_replacing_an_empty_destination(tmp_path, monkeypatch):
    """Fail and keep a directory that another writer creates first, even if it is empty."""
    base, model, package = (tmp_path / name for name in ("a", "b", "pkg"))
    write_model(base, MODELS)
    write_model(model, MODELS)
    rename = colmap_model_delta.rename_new_path

    def compete(staged, destination):
        destination.mkdir()
        rename(staged, destination)

    monkeypatch.setattr(colmap_model_delta, "rename_new_path", compete)
    with pytest.raises(FileExistsError):
        create_checkpoint(base, model, package)
    assert package.is_dir() and not list(package.iterdir())


def test_publish_rejects_a_nul_path_without_creating_its_prefix(tmp_path):
    """Reject a destination with a NUL byte before creating any part of its path."""
    base, model, prefix = (tmp_path / name for name in ("a", "b", "pkg"))
    write_model(base, MODELS)
    write_model(model, MODELS)

    with pytest.raises(ValueError, match="NUL"):
        create_checkpoint(base, model, prefix.with_name("pkg\0ignored"))
    assert not prefix.exists()
