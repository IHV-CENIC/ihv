"""Write and check the receipt that binds a Splat training overlay to its scene."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from ingestion.workflows.splat_training_overlay import (
    DEPTH_PRIOR,
    SKY_MASK,
    read_overlay,
    write_receipt,
)

TRAIN = ["view-01/train_000001.jpg", "view-02/train_000001.jpg"]
EVAL = "view-01/eval_000003.jpg"


def _scene(tmp_path: Path) -> tuple[Path, Path]:
    """Write a manifest with two training views and one eval view, and an empty overlay."""
    frames = [{"image": name, "split": "train", "sha256": "0" * 64} for name in TRAIN]
    frames.append({"image": EVAL, "split": "eval"})
    manifest = tmp_path / "scene/manifest.json"
    manifest.parent.mkdir()
    manifest.write_text(json.dumps({"schema_version": 1, "frames": frames}))
    overlay = tmp_path / "overlay"
    overlay.mkdir()
    return manifest, overlay


def _file(overlay: Path, key: str, image: str, data: bytes = b"view") -> Path:
    """Write one overlay file for a view and return its path."""
    path = (overlay / key / image).with_suffix(".bin")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data + image.encode())
    return path


def _frames(overlay: Path, key: str, images=TRAIN) -> list[dict]:
    """Return one frame per view, each with a new overlay file."""
    return [{"image": image, key: _file(overlay, key, image)} for image in images]


def test_written_receipt_records_each_file_and_binds_the_manifest(tmp_path):
    """Record the split from the manifest, the file path and hash, and the extra facts."""
    manifest, overlay = _scene(tmp_path)
    frames = _frames(overlay, "depth")
    frames[0]["median"] = 5.5
    receipt = write_receipt(overlay, manifest, DEPTH_PRIOR, frames, model="m", long_side=56)
    assert json.loads((overlay / "ready.json").read_text()) == receipt
    assert receipt["status"] == "depth_prior_prepared"
    assert (receipt["model"], receipt["long_side"]) == ("m", 56)
    assert receipt["manifest_sha256"] == hashlib.sha256(manifest.read_bytes()).hexdigest()
    first = receipt["frames"][0]
    path = overlay / "depth/view-01/train_000001.bin"
    assert first == {
        "image": TRAIN[0],
        "split": "train",
        "depth": "depth/view-01/train_000001.bin",
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "median": 5.5,
    }


def test_reader_returns_the_training_files_that_the_writer_bound(tmp_path):
    """The reader of the same kind accepts the receipt and leaves the eval views out."""
    manifest, overlay = _scene(tmp_path)
    frames = _frames(overlay, "sky", [*TRAIN, EVAL])
    receipt = write_receipt(overlay, manifest, SKY_MASK, frames)
    assert [row["split"] for row in receipt["frames"]] == ["train", "train", "eval"]
    files = read_overlay(overlay, manifest, SKY_MASK)
    assert files == {image: (overlay / "sky" / image).with_suffix(".bin") for image in TRAIN}


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda frames, overlay: frames.pop(), "do not cover the training views"),
        (
            lambda frames, overlay: frames.append(
                {"image": "view-09/train_000001.jpg", "depth": frames[0]["depth"]}
            ),
            "not in the scene manifest: view-09/train_000001.jpg",
        ),
        (
            lambda frames, overlay: frames[0].update(depth=overlay.parent / "elsewhere.bin"),
            "outside the overlay",
        ),
        (lambda frames, overlay: frames[0].update(sha256="0" * 64), "sha256"),
    ],
)
def test_writer_refuses_a_receipt_that_the_reader_would_not_accept(tmp_path, change, message):
    """Refuse a missing or unknown view, a file outside the overlay, and an owned field."""
    manifest, overlay = _scene(tmp_path)
    frames = _frames(overlay, "depth")
    (overlay.parent / "elsewhere.bin").write_bytes(b"x")
    change(frames, overlay)
    with pytest.raises(ValueError, match=message):
        write_receipt(overlay, manifest, DEPTH_PRIOR, frames)
    assert not (overlay / "ready.json").exists()


def test_writer_refuses_a_fact_that_the_receipt_owns(tmp_path):
    """A fact must not replace the status, the manifest hash, or the frames."""
    manifest, overlay = _scene(tmp_path)
    with pytest.raises(ValueError, match="status"):
        write_receipt(overlay, manifest, DEPTH_PRIOR, _frames(overlay, "depth"), status="x")


@pytest.mark.parametrize(
    ("damage", "message"),
    [
        (lambda receipt, overlay: receipt.update(status="draft"), "is not prepared"),
        (
            lambda receipt, overlay: receipt.update(manifest_sha256="0" * 64),
            "the sky masks belong to another scene manifest",
        ),
        (
            lambda receipt, overlay: receipt["frames"].pop(0),
            "the sky masks do not cover the training views",
        ),
        (
            lambda receipt, overlay: (overlay / receipt["frames"][0]["sky"]).write_bytes(b"x"),
            f"the sky mask differs from its record: {TRAIN[0]}",
        ),
    ],
)
def test_reader_rejects_an_overlay_that_does_not_match_the_scene(tmp_path, damage, message):
    """Reject a draft receipt, another manifest, a missing view, and a changed file."""
    manifest, overlay = _scene(tmp_path)
    receipt = write_receipt(overlay, manifest, SKY_MASK, _frames(overlay, "sky"))
    damage(receipt, overlay)
    (overlay / "ready.json").write_text(json.dumps(receipt))
    with pytest.raises(ValueError, match=message):
        read_overlay(overlay, manifest, SKY_MASK)


def test_reader_rejects_the_receipt_of_another_kind(tmp_path):
    """A sky mask receipt is not a depth prior receipt, even with the same views."""
    manifest, overlay = _scene(tmp_path)
    write_receipt(overlay, manifest, SKY_MASK, _frames(overlay, "sky"))
    with pytest.raises(ValueError, match="the depth prior overlay is not prepared"):
        read_overlay(overlay, manifest, DEPTH_PRIOR)
