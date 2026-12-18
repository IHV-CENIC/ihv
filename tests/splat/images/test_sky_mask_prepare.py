"""Infer binary sky masks for the views of one ground patch before the binding stage."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import numpy as np
from PIL import Image
import pytest

ROOT = Path(__file__).resolve().parents[3]
RUNTIME = ROOT / "splat/images/splat-trainer/runtime"
MODEL_SHA = "m" * 64


@pytest.fixture
def stage(monkeypatch):
    """Load the sky mask preparation module with the runtime folder on the import path."""
    monkeypatch.syspath_prepend(str(RUNTIME))
    monkeypatch.syspath_prepend(str(ROOT))
    spec = importlib.util.spec_from_file_location(
        "image_sky_mask_prepare", RUNTIME / "sky_mask_prepare.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_views(root: Path) -> tuple[Path, list[dict[str, str]]]:
    """Write one training view and one held-out view of 8 by 4 pixels."""
    images = root / "images"
    rows = []
    for index, split in enumerate(("train", "eval")):
        name = f"view-01/{split}_capture_{index:06d}.jpg"
        (images / name).parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (8, 4), (40 * index, 90, 160)).save(images / name, format="PNG")
        rows.append({"name": name, "split": split})
    return images, rows


def top_sky(rgb: Image.Image) -> np.ndarray:
    """Give sky probability 1 in the top half of the model input and 0 below it."""
    width, height = rgb.size
    sky = np.zeros((height, width), dtype=np.float32)
    sky[: height // 2] = 1.0
    return sky


def constant(score: int):
    """Return a predictor whose sky probability is score / 255 everywhere."""
    return lambda rgb: np.full((rgb.size[1], rgb.size[0]), score / 255, dtype=np.float32)


def run(stage, images, rows, output, predict, **options):
    """Call the stage with small test settings unless the test sets them."""
    settings = {
        "input_size": 14,
        "threshold": 0.5,
        "model": "da3metric-large",
        "model_sha256": MODEL_SHA,
        "sky_fraction": (0.0, 1.0),
    }
    return stage.prepare(images, rows, output, predict, **{**settings, **options})


def test_masks_mark_the_sky_and_record_each_view(stage, tmp_path):
    """Write a 0 or 255 mask at the view size and bind it to the view digest."""
    images, rows = write_views(tmp_path)
    proof = run(stage, images, rows, tmp_path / "sky", top_sky)
    assert proof["status"] == "sky_masks_inferred"
    assert (proof["threshold"], proof["input_size"], proof["model_sha256"]) == (
        0.5,
        14,
        MODEL_SHA,
    )
    assert json.loads((tmp_path / "sky/ready.json").read_text()) == proof
    assert [frame["split"] for frame in proof["frames"]] == ["train", "eval"]
    for row, frame in zip(rows, proof["frames"], strict=True):
        mask = np.asarray(Image.open(tmp_path / "sky" / frame["sky"]))
        assert mask.shape == (4, 8)
        assert (mask[:2] == 255).all() and (mask[2:] == 0).all()
        view = (images / row["name"]).read_bytes()
        assert frame["image_sha256"] == hashlib.sha256(view).hexdigest()
        saved = (tmp_path / "sky" / frame["sky"]).read_bytes()
        assert frame["sha256"] == hashlib.sha256(saved).hexdigest()
        assert frame["sky_pixels"] == 16
    assert proof["train_sky_fraction"] == 0.5


def test_a_score_at_the_threshold_counts_as_sky(stage, tmp_path):
    """A score of 128 of 255 is sky at threshold 0.50, and a score of 127 is not."""
    images, rows = write_views(tmp_path)
    at = run(stage, images, rows, tmp_path / "at", constant(128))
    below = run(stage, images, rows, tmp_path / "below", constant(127))
    assert at["train_sky_fraction"] == 1.0
    assert below["train_sky_fraction"] == 0.0


def test_implausible_sky_leaves_no_output(stage, tmp_path):
    """Hold a run whose training sky fraction is outside the bounds, and keep no folder."""
    images, rows = write_views(tmp_path)
    with pytest.raises(ValueError, match="sky fraction"):
        run(stage, images, rows, tmp_path / "sky", constant(255), sky_fraction=(0.002, 0.65))
    assert not (tmp_path / "sky").exists()
    assert list(tmp_path.glob(".sky.pending-*")) == []


def test_the_stage_never_replaces_an_output(stage, tmp_path):
    """Refuse an output folder that exists, and a model output of the wrong shape."""
    images, rows = write_views(tmp_path)
    (tmp_path / "sky").mkdir()
    with pytest.raises(FileExistsError):
        run(stage, images, rows, tmp_path / "sky", top_sky)
    with pytest.raises(ValueError, match="shape"):
        run(stage, images, rows, tmp_path / "other", lambda rgb: np.zeros((3, 3)))
