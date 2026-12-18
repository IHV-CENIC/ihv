"""Train opacity against verified sky masks in the guarded trainer runtime."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import types

import numpy as np
from PIL import Image, ImageFilter
import pytest

ROOT = Path(__file__).resolve().parents[3]
RUNTIME = ROOT / "splat/images/splat-trainer/runtime"


@pytest.fixture
def sky(monkeypatch):
    """Load the image-owned module with the runtime folder on the import path."""
    monkeypatch.syspath_prepend(str(RUNTIME))
    monkeypatch.syspath_prepend(str(ROOT))
    spec = importlib.util.spec_from_file_location(
        "image_sky_losses", RUNTIME / "sky_losses.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.parametrize("radius", [3, 8, 15])
def test_grow_matches_square_max_and_min_filters(sky, radius):
    """Dilate and erode like a square rank filter with replicated borders."""
    mask = np.random.default_rng(radius).random((61, 47)) > 0.93
    image = Image.fromarray(mask.astype(np.uint8) * 255)
    size = 2 * radius + 1
    dilated = np.asarray(image.filter(ImageFilter.MaxFilter(size))) == 255
    eroded = np.asarray(image.filter(ImageFilter.MinFilter(size))) == 255
    assert np.array_equal(sky.grow(mask, radius), dilated)
    assert np.array_equal(~sky.grow(~mask, radius), eroded)


def _view(height=40, width=12, horizon=20):
    """Return a view with sky above the horizon and green foreground below it."""
    rows = np.arange(height)[:, None].repeat(width, axis=1)
    target = rows < horizon
    rgb = np.zeros((height, width, 3), np.uint8)
    rgb[...] = (40, 120, 40)
    rgb[target] = (120, 160, 230)
    return target, ~target, rgb, rows


def test_silhouette_masks_split_the_sky_edge_from_safe_foreground(sky):
    """Mark a band inside the sky, leave a band below it out of RGB, and protect foliage."""
    target, valid, rgb, rows = _view()
    rgb[30, 5] = (10, 10, 200)
    policy = sky.sky_policy({"overlay": "o", "image_root": "i"})
    edge, uncertain, foreground = sky.silhouette_masks(target, valid, rgb, policy)
    assert np.array_equal(edge, target & (rows >= 20 - 8))
    assert np.array_equal(uncertain, (rows >= 20) & (rows < 23))
    expected = (rows >= 23) & (rows < 20 + 15)
    expected[30, 5] = False
    assert np.array_equal(foreground, expected)
    assert not (edge & foreground).any()


def test_loss_terms_pull_sky_down_and_foreground_up(sky):
    """Weight the mean opacity on each region, and drop a silhouette term at zero weight."""
    target, valid, rgb, _ = _view()
    policy = sky.sky_policy({"overlay": "o", "image_root": "i"})
    edge, _, foreground = sky.silhouette_masks(target, valid, rgb, policy)
    alpha = np.full(target.shape, 0.25)
    masks = {"sky": target, "edge": edge, "foreground": foreground}
    terms = sky.sky_loss_terms(alpha, masks, policy)
    assert terms == pytest.approx(
        {
            "sky_alpha_loss": 0.05 * 0.25,
            "sky_silhouette": 0.08 * 0.25,
            "foreground_silhouette": 0.06 * (0.9 - 0.25),
        }
    )
    only_sky = sky.sky_policy(
        {"overlay": "o", "image_root": "i", "edge_weight": 0, "foreground_weight": 0}
    )
    empty = {key: np.zeros_like(target) for key in masks}
    assert sky.sky_loss_terms(alpha, empty, only_sky) == {"sky_alpha_loss": 0}


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"overlay": ""}, "overlay"),
        ({"sky_wieght": 0.1}, "unknown"),
        ({"sky_weight": 0}, "sky_weight"),
        ({"edge_weight": 1}, "edge_weight"),
        ({"foreground_minimum": 1.5}, "foreground_minimum"),
        ({"near_pixels": 3}, "near_pixels"),
        ({"edge_pixels": 2.5}, "edge_pixels"),
    ],
)
def test_sky_policy_rejects_invalid_settings(sky, change, message):
    """Reject a missing overlay, an unknown key, and out-of-range weights and bands."""
    with pytest.raises(ValueError, match=message):
        sky.sky_policy({"overlay": "o", "image_root": "i", **change})


def _scene(tmp_path: Path, *, height=40, width=12):
    """Write a scene manifest and a sky overlay for two training views and one eval view."""
    scene = tmp_path / "scene"
    scene.mkdir()
    names = ["view-01/train_capture_000001.jpg", "view-02/train_capture_000001.jpg"]
    frames = [{"image": name, "split": "train", "sha256": "0" * 64} for name in names]
    frames.append({"image": "view-01/eval_capture_000003.jpg", "split": "eval"})
    (scene / "manifest.json").write_text(json.dumps({"schema_version": 1, "frames": frames}))
    overlay = tmp_path / "overlay"
    records = []
    target, _, _, _ = _view(height // 2, width // 2, horizon=10)
    for name in names:
        path = (overlay / "sky" / name).with_suffix(".png")
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(target.astype(np.uint8) * 255).save(path)
        relative = path.relative_to(overlay).as_posix()
        records.append(
            {"image": name, "split": "train", "sky": relative, "sha256": _sha(path)}
        )
    proof = {
        "status": "sky_loss_masks_prepared",
        "manifest_sha256": _sha(scene / "manifest.json"),
        "frames": records,
    }
    (overlay / "ready.json").write_text(json.dumps(proof))
    return scene, overlay, names


def test_read_overlay_binds_each_training_view_to_its_mask(sky, tmp_path):
    """Return the checked sky mask path of every training view."""
    scene, overlay, names = _scene(tmp_path)
    masks = sky.read_overlay(overlay, scene / "manifest.json")
    assert sorted(masks) == names
    assert masks[names[0]] == overlay / "sky/view-01/train_capture_000001.png"


@pytest.mark.parametrize(
    ("damage", "message"),
    [
        (lambda proof, overlay: proof.update(status="draft"), "not prepared"),
        (lambda proof, overlay: proof.update(manifest_sha256="0" * 64), "another scene"),
        (lambda proof, overlay: proof["frames"].pop(), "cover"),
        (
            lambda proof, overlay: (overlay / proof["frames"][0]["sky"]).write_bytes(b"x"),
            "differs",
        ),
    ],
)
def test_read_overlay_rejects_a_mask_that_does_not_match_the_scene(
    sky, tmp_path, damage, message
):
    """Reject a draft overlay, another manifest, a missing view, and a changed mask file."""
    scene, overlay, _ = _scene(tmp_path)
    proof = json.loads((overlay / "ready.json").read_text())
    damage(proof, overlay)
    (overlay / "ready.json").write_text(json.dumps(proof))
    with pytest.raises(ValueError, match=message):
        sky.read_overlay(overlay, scene / "manifest.json")


def test_row_masks_resize_the_sky_mask_and_drop_the_uncertain_band(sky, tmp_path):
    """Scale the mask to the cached image, and keep the uncertain band out of RGB."""
    scene, overlay, names = _scene(tmp_path)
    path = sky.read_overlay(overlay, scene / "manifest.json")[names[0]]
    target, valid, rgb, rows = _view()
    policy = sky.sky_policy({"overlay": str(overlay), "image_root": "images"})
    masks = sky.sky_row_masks(path, rgb, valid, policy)
    assert np.array_equal(masks["sky"], target)
    assert np.array_equal(masks["rgb"], valid & (rows >= 23))
    plain = sky.sky_policy({**policy, "uncertain_pixels": 0})
    assert np.array_equal(sky.sky_row_masks(path, rgb, valid, plain)["rgb"], valid)


def test_row_masks_reject_a_sky_mask_inside_the_rgb_mask(sky, tmp_path):
    """Sky pixels must already be outside the RGB loss mask of the training cache."""
    scene, overlay, names = _scene(tmp_path)
    path = sky.read_overlay(overlay, scene / "manifest.json")[names[0]]
    target, _, rgb, _ = _view()
    policy = sky.sky_policy({"overlay": str(overlay), "image_root": "images"})
    with pytest.raises(ValueError, match="RGB loss mask"):
        sky.sky_row_masks(path, rgb, np.ones_like(target), policy)
    gray = tmp_path / "gray.png"
    Image.fromarray(np.full(target.shape, 128, np.uint8)).save(gray)
    with pytest.raises(ValueError, match="binary"):
        sky.sky_row_masks(gray, rgb, ~target, policy)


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


@pytest.mark.parametrize("in_scene", [False, True])
def test_install_binds_training_rows_and_adds_the_loss_terms(
    sky, tmp_path, monkeypatch, in_scene
):
    """Wrap the cached-image loader and the Splatfacto loss, and leave eval rows alone.

    The overlay is an absolute path, or a path in the scene folder such as ``input/sky``.
    The trainer does not run from the scene folder.
    """
    scene, overlay, names = _scene(tmp_path)
    setting = str(overlay)
    if in_scene:
        setting = "input/sky"
        (scene / "input").mkdir()
        overlay.rename(scene / setting)
    monkeypatch.chdir(tmp_path)
    target, valid, rgb, _ = _view()

    class Manager:
        train_dataset = types.SimpleNamespace(
            image_filenames=[scene / "images" / name for name in names]
        )

        def _load_images(self, split, cache_images_device):
            count = len(names) if split == "train" else 1
            return [
                {"image": _tensor(rgb), "mask": _tensor(valid[..., None])}
                for _ in range(count)
            ]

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
    record = sky.install(scene, {"overlay": setting, "image_root": "images"})
    assert record["views"] == 2

    manager = Manager()
    assert "sky_loss_sky" not in manager._load_images("eval", "cpu")[0]
    rows = manager._load_images("train", "cpu")
    assert np.array_equal(rows[0]["sky_loss_sky"][..., 0], target)
    assert not (rows[0]["mask"][..., 0] & ~valid).any()
    full = {"accumulation": _tensor(np.full((40, 12, 1), 0.25))}
    losses = Model().get_loss_dict(full, rows[0])
    assert losses["main_loss"] == 1.0
    assert losses["sky_alpha_loss"] == pytest.approx(0.05 * 0.25)
    half = {"accumulation": _tensor(np.full((20, 6, 1), 0.25))}
    assert Model().get_loss_dict(half, rows[0])["sky_alpha_loss"] == pytest.approx(0.05 * 0.25)
    Model.training = False
    assert Model().get_loss_dict(full, rows[0]) == {"main_loss": 1.0}


def test_command_install_runs_only_for_training_with_a_policy(sky, monkeypatch):
    """Install for ns-train when the policy variable is set, and never for eval or export."""
    calls = []
    monkeypatch.setattr(sky, "install", lambda scene, config: calls.append(config) or {})
    policy = {"SPLAT_SKY_LOSS_JSON": json.dumps({"overlay": "o", "image_root": "i"})}
    assert sky.install_for_command("nerfstudio.scripts.eval", Path("s"), policy) is None
    assert sky.install_for_command("nerfstudio.scripts.train", Path("s"), {}) is None
    assert sky.install_for_command("nerfstudio.scripts.train", Path("s"), policy) == {}
    assert calls == [{"overlay": "o", "image_root": "i"}]


def test_entrypoint_installs_the_sky_losses_over_the_cached_rows():
    """Wrap the native cache loader, and patch the owners before the command starts."""
    source = (RUNTIME / "shared_cached_entrypoint.py").read_text()
    cache = source.index("install_native_cache_loader(scene")
    losses = source.index("install_sky_losses(module, scene, os.environ)")
    start = source.index("import_module(module).entrypoint()")
    assert source.index("module = sys.argv.pop(1)") < losses
    assert cache < losses < start
