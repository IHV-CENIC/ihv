"""Stage a qualified native scene on local scratch and record the headroom it leaves."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[3]
QUALIFIED = "shared_pose_direction_geometry_and_sources_qualified"


@pytest.fixture
def staging():
    """Load the trainer's staging script as a module without running its main."""
    path = ROOT / "splat/images/splat-trainer/runtime/stage_training_inputs.py"
    spec = importlib.util.spec_from_file_location("image_stage_training_inputs", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _scene(root: Path, image: bytes = b"frame") -> Path:
    """Write one qualified scene with a model file, a cache shard, and one frame."""
    for name, data in {
        "sfm/cameras.bin": b"cameras",
        "training-cache-v3/train.pt": b"cache",
        "input/images/a.jpg": image,
    }.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(data)
    manifest = {"frames": [{"image": "a.jpg", "sha256": hashlib.sha256(b"frame").hexdigest()}]}
    (root / "manifest.json").write_text(json.dumps(manifest))
    (root / "expected-images.json").write_text("[]")
    ready = {"status": QUALIFIED, "model_files": {"cameras": "c"}, "manifest_sha256": "m"}
    (root / "inputs-ready.json").write_text(json.dumps(ready))
    return root


def test_staging_records_the_scratch_headroom_before_and_after_the_copy(
    staging, tmp_path, monkeypatch
):
    """Give the free bytes of the target file system before and after the staged copy."""
    source = _scene(tmp_path / "persistent")
    target = tmp_path / "scratch" / "scene"
    target.mkdir(parents=True)
    free = iter([1_000, 400])
    seen = []

    def disk_usage(path):
        seen.append(Path(path))
        return SimpleNamespace(free=next(free))

    monkeypatch.setattr(shutil, "disk_usage", disk_usage)

    record = staging.stage([(source, target)])

    assert record["phase"] == "local_scratch_staging"
    assert record["scenes"] == 1
    assert record["files"] == 6
    assert record["bytes"] == sum(p.stat().st_size for p in target.rglob("*") if p.is_file())
    assert record["scratch"] == [
        {"path": str(target), "free_bytes_before": 1_000, "free_bytes_after": 400}
    ]
    assert seen == [target, target]
    assert (target / "input/images/a.jpg").read_bytes() == b"frame"


def test_staging_measures_a_missing_target_on_its_nearest_parent(
    staging, tmp_path, monkeypatch
):
    """Read the headroom of a target that the copy creates from the folder that holds it."""
    seen = []
    monkeypatch.setattr(
        shutil, "disk_usage", lambda path: seen.append(Path(path)) or SimpleNamespace(free=1)
    )

    assert staging.free_bytes(tmp_path / "new" / "scene") == 1
    assert seen == [tmp_path]


def test_staging_stops_on_a_frame_that_does_not_match_its_hash(staging, tmp_path):
    """Refuse a staged frame whose bytes differ from the manifest hash."""
    source = _scene(tmp_path / "persistent", image=b"changed")
    target = tmp_path / "scratch" / "scene"
    target.mkdir(parents=True)

    with pytest.raises(AssertionError):
        staging.stage([(source, target)])
