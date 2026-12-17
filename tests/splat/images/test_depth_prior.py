"""Train splat depth against a verified monocular depth prior in the trainer runtime."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import types

import numpy as np
from PIL import Image
import pytest

ROOT = Path(__file__).resolve().parents[3]
RUNTIME = ROOT / "splat/images/splat-trainer/runtime"


def _load(monkeypatch, name: str):
    """Load an image-owned module with the runtime folder on the import path."""
    monkeypatch.syspath_prepend(str(RUNTIME))
    monkeypatch.syspath_prepend(str(ROOT))
    spec = importlib.util.spec_from_file_location(f"image_{name}", RUNTIME / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def depth(monkeypatch):
    """Load the depth prior loss module."""
    return _load(monkeypatch, "depth_prior")


@pytest.fixture
def prepare(monkeypatch):
    """Load the depth prior preparation module."""
    return _load(monkeypatch, "depth_prior_prepare")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class FakeTensor(np.ndarray):
    """Stand in for a CPU tensor with the methods that the adapter calls."""

    def unsqueeze(self, dim):
        return np.expand_dims(self, dim).view(FakeTensor)

    def pin_memory(self):
        return self

    def numpy(self):
        return np.asarray(self)

    def to(self, device, non_blocking=False):
        return self


def _tensor(array) -> FakeTensor:
    return np.asarray(array).view(FakeTensor)


def _scene(tmp_path: Path, *, height=20, width=36):
    """Write a scene with two training views, one eval view, and a prepared depth overlay."""
    scene = tmp_path / "scene"
    names = ["drone-flight/train_p0001_000001.jpg", "drone-flight/train_p0001_000002.jpg"]
    for name in names + ["drone-flight/eval_p0001_000003.jpg"]:
        path = scene / "input/images" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(np.full((height, width, 3), 90, np.uint8)).save(path)
    frames = [{"image": name, "split": "train", "sha256": "0" * 64} for name in names]
    frames.append({"image": "drone-flight/eval_p0001_000003.jpg", "split": "eval"})
    (scene / "manifest.json").write_text(json.dumps({"frames": frames}))
    overlay = tmp_path / "overlay"
    records = []
    rows = np.linspace(4.0, 12.0, height // 2, dtype=np.float32)[:, None]
    prior = np.repeat(rows, width // 2, axis=1).astype(np.float16)
    for name in names:
        path = (overlay / "depth" / name).with_suffix(".npy")
        path.parent.mkdir(parents=True, exist_ok=True)
        np.save(path, prior)
        relative = path.relative_to(overlay).as_posix()
        record = {"image": name, "split": "train", "depth": relative, "sha256": _sha(path)}
        records.append(record)
    proof = {
        "status": "depth_prior_prepared",
        "manifest_sha256": _sha(scene / "manifest.json"),
        "frames": records,
    }
    (overlay / "ready.json").write_text(json.dumps(proof))
    return scene, overlay, names


def test_pearson_loss_ignores_scale_and_shift_and_follows_the_mask(depth):
    """A depth that differs from the prior by scale and shift costs nothing inside the mask."""
    prior = np.arange(48, dtype=np.float64).reshape(6, 8) + 3.0
    mask = np.ones_like(prior, dtype=bool)
    assert depth.pearson_loss(2.5 * prior + 7.0, prior, mask) == pytest.approx(0.0, abs=1e-9)
    assert depth.pearson_loss(-prior, prior, mask) == pytest.approx(2.0)
    noisy = prior.copy()
    noisy[0, 0] = 1000.0
    outside = mask.copy()
    outside[0, 0] = False
    assert depth.pearson_loss(noisy, prior, outside) == pytest.approx(0.0, abs=1e-9)
    assert depth.pearson_loss(noisy, prior, mask) > 0.1


def test_pearson_loss_is_zero_with_too_few_pixels(depth):
    """A view with fewer valid pixels than the minimum adds no term and no gradient."""
    prior = np.arange(48, dtype=np.float64).reshape(6, 8)
    mask = np.zeros_like(prior, dtype=bool)
    mask[0, :3] = True
    assert depth.pearson_loss(-prior, prior, mask) == 0.0


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"weight": 0}, "weight"),
        ({"weight": 1.5}, "weight"),
        ({"weight": True}, "weight"),
        ({"alpha_minimum": 1.0}, "alpha_minimum"),
        ({"min_pixels": 0}, "min_pixels"),
        ({"overlay": ""}, "overlay"),
        ({"spare": 1}, "unknown"),
    ],
)
def test_depth_policy_rejects_invalid_settings(depth, change, message):
    """Reject a missing input, an unknown key, and a value out of range."""
    config = {"overlay": "o", "image_root": "input/images", **change}
    with pytest.raises(ValueError, match=message):
        depth.depth_policy(config)


def test_read_overlay_binds_each_training_view_to_its_depth(depth, tmp_path):
    """Return the checked prior path of every training view."""
    scene, overlay, names = _scene(tmp_path)
    priors = depth.read_overlay(overlay, scene / "manifest.json")
    assert sorted(priors) == names
    assert priors[names[0]] == overlay / "depth/drone-flight/train_p0001_000001.npy"


@pytest.mark.parametrize(
    ("damage", "message"),
    [
        (lambda proof, overlay: proof.update(status="draft"), "not prepared"),
        (lambda proof, overlay: proof.update(manifest_sha256="0" * 64), "another scene"),
        (lambda proof, overlay: proof["frames"].pop(), "cover"),
        (
            lambda proof, overlay: (overlay / proof["frames"][0]["depth"]).write_bytes(b"x"),
            "differs",
        ),
    ],
)
def test_read_overlay_rejects_a_prior_that_does_not_match_the_scene(
    depth, tmp_path, damage, message
):
    """Reject a draft overlay, another manifest, a missing view, and a changed prior file."""
    scene, overlay, _ = _scene(tmp_path)
    proof = json.loads((overlay / "ready.json").read_text())
    damage(proof, overlay)
    (overlay / "ready.json").write_text(json.dumps(proof))
    with pytest.raises(ValueError, match=message):
        depth.read_overlay(overlay, scene / "manifest.json")


def test_row_prior_resizes_to_the_cached_view_and_rejects_bad_depth(depth, tmp_path):
    """Resize the prior to the cached image, and reject a prior with no usable depth."""
    scene, overlay, names = _scene(tmp_path)
    path = depth.read_overlay(overlay, scene / "manifest.json")[names[0]]
    prior = depth.row_prior(path, (20, 36))
    assert prior.shape == (20, 36)
    assert prior.dtype == np.float32
    assert prior[0, 0] < prior[-1, 0]
    bad = tmp_path / "bad.npy"
    np.save(bad, np.full((10, 18), np.nan, np.float16))
    with pytest.raises(ValueError, match="usable depth"):
        depth.row_prior(bad, (20, 36))


def test_install_binds_training_rows_and_adds_the_depth_term(depth, tmp_path, monkeypatch):
    """Wrap the cached-image loader and the Splatfacto loss, and leave eval rows alone."""
    scene, overlay, names = _scene(tmp_path)

    class Manager:
        train_dataset = types.SimpleNamespace(
            image_filenames=[scene / "input/images" / name for name in names]
        )

        def _load_images(self, split, cache_images_device):
            count = len(names) if split == "train" else 1
            image = np.zeros((20, 36, 3), np.uint8)
            mask = np.ones((20, 36, 1), bool)
            return [{"image": _tensor(image), "mask": _tensor(mask)} for _ in range(count)]

    class Model:
        training = True

        def get_loss_dict(self, outputs, batch, metrics_dict=None):
            return {"main_loss": 1.0}

        def _downscale_if_required(self, image):
            return image[::2, ::2]

    datamanager = types.ModuleType("full_images_datamanager")
    datamanager.FullImageDatamanager = Manager
    splatfacto = types.ModuleType("splatfacto")
    splatfacto.SplatfactoModel = Model
    monkeypatch.setitem(sys.modules, "torch", types.SimpleNamespace(from_numpy=_tensor))
    monkeypatch.setitem(
        sys.modules, "nerfstudio.data.datamanagers.full_images_datamanager", datamanager
    )
    monkeypatch.setitem(sys.modules, "nerfstudio.models.splatfacto", splatfacto)
    record = depth.install(scene, {"overlay": str(overlay), "image_root": "input/images"})
    assert record["views"] == 2

    manager = Manager()
    assert "depth_prior" not in manager._load_images("eval", "cpu")[0]
    rows = manager._load_images("train", "cpu")
    prior = rows[0]["depth_prior"][..., 0]
    alpha = _tensor(np.ones((20, 36, 1)))
    matched = {"depth": _tensor(3.0 * prior[..., None] + 1.0), "accumulation": alpha}
    losses = Model().get_loss_dict(matched, rows[0])
    assert losses["main_loss"] == 1.0
    assert losses["depth_prior_loss"] == pytest.approx(0.0, abs=1e-6)
    reversed_depth = {"depth": _tensor(-prior[..., None]), "accumulation": alpha}
    assert Model().get_loss_dict(reversed_depth, rows[0])["depth_prior_loss"] == pytest.approx(
        0.05 * 2.0
    )
    half = {
        "depth": _tensor(-prior[::2, ::2, None]),
        "accumulation": _tensor(np.ones((10, 18, 1))),
    }
    assert Model().get_loss_dict(half, rows[0])["depth_prior_loss"] == pytest.approx(0.1)
    with pytest.raises(ValueError, match="output-depth-during-training"):
        Model().get_loss_dict({"depth": None, "accumulation": alpha}, rows[0])
    Model.training = False
    assert Model().get_loss_dict(matched, rows[0]) == {"main_loss": 1.0}


def test_command_install_runs_only_for_training_with_a_policy(depth, monkeypatch):
    """Install for ns-train when the policy variable is set, and never for eval or export."""
    calls = []
    monkeypatch.setattr(depth, "install", lambda scene, config: calls.append(config) or {})
    policy = {"SPLAT_DEPTH_PRIOR_JSON": json.dumps({"overlay": "o", "image_root": "i"})}
    assert depth.install_for_command("nerfstudio.scripts.eval", Path("s"), policy) is None
    assert depth.install_for_command("nerfstudio.scripts.train", Path("s"), {}) is None
    assert depth.install_for_command("nerfstudio.scripts.train", Path("s"), policy) == {}
    assert calls == [{"overlay": "o", "image_root": "i"}]


def test_entrypoint_installs_the_depth_prior_over_the_cached_rows():
    """Wrap the native cache loader, and patch the owners before the command starts."""
    source = (RUNTIME / "shared_cached_entrypoint.py").read_text()
    cache = source.index("install_native_cache_loader(scene")
    prior = source.index("install_depth_prior(module, scene, os.environ)")
    start = source.index("import_module(module).entrypoint()")
    assert source.index("module = sys.argv.pop(1)") < prior
    assert cache < prior < start


def test_model_size_keeps_the_aspect_on_the_patch_grid(prepare):
    """Fit the long side, round both sides to the 14 px patch grid, and keep the aspect."""
    assert prepare.model_size(1920, 1080, 1008) == (1008, 574)
    assert prepare.model_size(1080, 1920, 1008) == (574, 1008)
    assert prepare.model_size(640, 640, 1008) == (1008, 1008)


def test_prepare_writes_a_bound_overlay_that_the_loader_accepts(prepare, depth, tmp_path):
    """Write one prior per training view, bound to the manifest, that read_overlay accepts."""
    scene, _, names = _scene(tmp_path)
    seen = []

    def predict(rgb: Image.Image) -> np.ndarray:
        seen.append(rgb.size)
        width, height = rgb.size
        return np.tile(np.linspace(2.0, 9.0, height, dtype=np.float32)[:, None], (1, width))

    output = tmp_path / "prepared"
    proof = prepare.prepare(
        scene,
        output,
        predict,
        image_root="input/images",
        long_side=56,
        model="test-model",
        model_sha256="1" * 64,
    )
    assert proof["status"] == "depth_prior_prepared"
    assert seen == [(56, 28), (56, 28)]
    assert [row["image"] for row in proof["frames"]] == names
    priors = depth.read_overlay(output, scene / "manifest.json")
    assert sorted(priors) == names
    assert np.load(priors[names[0]]).dtype == np.float16
    assert proof["frames"][0]["median"] == pytest.approx(5.5, abs=0.2)
