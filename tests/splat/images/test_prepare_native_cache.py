"""Write the native training cache and its receipts on a CPU worker of the trainer image."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import types

import pytest

ROOT = Path(__file__).resolve().parents[3]
RUNTIME = ROOT / "splat/images/splat-trainer/runtime"
NATIVE = "nerfstudio.data.datamanagers.full_images_datamanager"


def _sha(path: Path) -> str:
    """Return the SHA-256 of one file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _install(monkeypatch, dotted: str, **attributes) -> types.ModuleType:
    """Register a fake module, its parent packages, and the attributes that link them."""
    parts = dotted.split(".")
    module = types.ModuleType(dotted)
    vars(module).update(attributes)
    monkeypatch.setitem(sys.modules, dotted, module)
    for end in range(len(parts) - 1, 0, -1):
        name = ".".join(parts[:end])
        if name not in sys.modules:
            monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
        child = sys.modules[".".join(parts[: end + 1])]
        monkeypatch.setattr(sys.modules[name], parts[end], child, raising=False)
    return module


def _load(name: str) -> types.ModuleType:
    """Load one runtime module from its file."""
    spec = importlib.util.spec_from_file_location(f"image_{name}", RUNTIME / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Tensor:
    """Stand in for a cached image or mask tensor."""

    def __init__(self, dtype: str, size: int, total: int = 0):
        self.dtype, self.size, self.total = dtype, size, total

    def numel(self) -> int:
        """Return the element count."""
        return self.size

    def element_size(self) -> int:
        """Return one byte for each element."""
        return 1

    def sum(self) -> int:
        """Return the count of true mask pixels."""
        return self.total

    def float(self) -> _Tensor:
        """Return the same tensor."""
        return self

    def mean(self):
        """Return the fraction of true mask pixels."""
        return self.total / self.size


@pytest.fixture
def stage(monkeypatch):
    """Load the cache stage over fake native libraries, and return it with its records."""
    calls: dict[str, list] = {"cv2": [], "threads": []}
    torch = types.SimpleNamespace(
        __version__="fake",
        uint8="uint8",
        bool="bool",
        cuda=types.SimpleNamespace(is_available=lambda: False),
        set_num_threads=calls["threads"].append,
        Tensor=type("Tensor", (), {}),
    )
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(
        sys.modules, "cv2", types.SimpleNamespace(setNumThreads=calls["cv2"].append)
    )
    native = _install(monkeypatch, NATIVE, FullImageDatamanager=type("Manager", (), {}))
    monkeypatch.syspath_prepend(str(ROOT))
    cache = _load("prepared_cache")
    monkeypatch.setitem(sys.modules, "prepared_cache", cache)
    module = _load("prepare_native_cache")
    monkeypatch.setattr(module, "peak_resident_kib", lambda: 1000)
    return types.SimpleNamespace(module=module, cache=cache, native=native, calls=calls)


def _scene(tmp_path: Path, stage) -> tuple[Path, Path]:
    """Write a qualified scene with two training views, one held-out view, and loss masks."""
    scene = tmp_path / "scene"
    model = scene / "sfm/registered"
    model.mkdir(parents=True)
    for name in ("cameras.bin", "images.bin", "points3D.bin"):
        (model / name).write_bytes(name.encode())
    frames = []
    for name in ("a.jpg", "b.jpg", "c.jpg"):
        image = scene / "input/images" / name
        mask = (scene / "input/masks" / name).with_suffix(".png")
        for path in (image, mask):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(f"{path.parent.name} {name}".encode())
        frames.append({"image": name, "sha256": _sha(image), "mask_sha256": _sha(mask)})
    (scene / "manifest.json").write_text(json.dumps({"frames": frames}))
    (scene / "expected-images.json").write_text(
        json.dumps([{"name": "c.jpg", "split": "eval"}])
    )
    ready = {
        "status": stage.module.QUALIFIED,
        "manifest_sha256": _sha(scene / "manifest.json"),
        "model_files": {path.name: {"sha256": _sha(path)} for path in model.iterdir()},
        "splits": {"train": 2, "eval": 1},
    }
    (scene / "inputs-ready.json").write_text(json.dumps(ready))
    return scene, model


def _config(scene: Path, stage, *, mask_total: int = 6, factor: int = 1):
    """Return a native trainer config whose parser and data manager read the scene."""
    calls: dict[str, list] = {"setup": [], "downscale": []}

    class Parser:
        def get_dataparser_outputs(self, split):
            """Return the cameras and image paths of one split."""
            names = ["a.jpg", "b.jpg"] if split == "train" else ["c.jpg"]
            paths = [scene / "input/images" / name for name in names]
            return types.SimpleNamespace(cameras=names, image_filenames=paths)

        def _downscale_images(self, paths, output, factor, rounding):
            """Write each downscaled view that the stage asks for."""
            calls["downscale"].append([path.name for path in paths])
            for path in paths:
                output(path).parent.mkdir(parents=True, exist_ok=True)
                output(path).write_bytes(b"small")

    def row() -> dict:
        return {"image": _Tensor("uint8", 12), "mask": _Tensor("bool", 12, mask_total)}

    manager = stage.native.FullImageDatamanager()
    manager.cached_train, manager.cached_eval = [row(), row()], [row()]

    def setup(**kwargs):
        calls["setup"].append(kwargs)
        return manager

    parser = types.SimpleNamespace(
        images_path=Path("input/images"),
        masks_path=Path("input/masks"),
        downscale_factor=factor,
        downscale_rounding_mode="floor",
        setup=Parser,
    )
    datamanager = types.SimpleNamespace(
        cache_images="cpu", cache_images_type="uint8", dataparser=parser, setup=setup
    )
    return types.SimpleNamespace(
        pipeline=types.SimpleNamespace(datamanager=datamanager)
    ), calls


def _save(records: list):
    """Return a cache writer that records its call and writes a cache receipt."""

    def save(manager, destination, binding):
        records.append({"manager": manager, "destination": destination, "binding": binding})
        destination.mkdir()
        (destination / "ready.json").write_text(json.dumps({"binding": binding}))

    return save


def test_train_arguments_split_the_worker_arguments_as_bash_read_does(stage):
    """Use the words that ``read -r -a`` gives the worker, so both build the same manager."""
    text = "  --a 1\t\t--b  'x y'  colmap --masks-path input/masks \nsecond line"
    words = subprocess.run(
        ["bash", "-c", 'read -r -a words <<<"$ARGS"; printf "%s\\n" "${words[@]}"'],
        env={"ARGS": text, "PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    assert stage.module.train_arguments("splatfacto", Path("/s"), text) == [
        "splatfacto",
        "--data",
        "/s",
        *words,
    ]


def test_trainer_config_gives_the_scene_to_the_manager_and_its_parser(stage, monkeypatch):
    """Set ``--data`` on the data manager and its parser, as ``ns-train`` does."""
    seen = []

    def cli(union, args):
        seen.append((union, args))
        parser = types.SimpleNamespace(data=None)
        datamanager = types.SimpleNamespace(data=None, dataparser=parser)
        return types.SimpleNamespace(
            data=Path(args[2]), pipeline=types.SimpleNamespace(datamanager=datamanager)
        )

    monkeypatch.setitem(sys.modules, "tyro", types.SimpleNamespace(cli=cli))
    _install(
        monkeypatch, "nerfstudio.configs.method_configs", AnnotatedBaseConfigUnion="union"
    )
    config = stage.module.trainer_config("splatfacto", Path("/s"), "--x 1 colmap")
    assert seen == [("union", ["splatfacto", "--data", "/s", "--x", "1", "colmap"])]
    assert config.pipeline.datamanager.data == Path("/s")
    assert config.pipeline.datamanager.dataparser.data == Path("/s")


def test_prepare_writes_the_receipts_that_the_gpu_worker_accepts(stage, tmp_path):
    """Save the bound cache, then write the two receipts with the statuses the worker reads."""
    scene, model = _scene(tmp_path, stage)
    config, calls = _config(scene, stage)
    records: list = []
    result = stage.module.prepare(
        scene, model, config, workers=2, host_memory_bytes=2**30, save=_save(records)
    )
    worker = (RUNTIME / "training-worker.sh").read_text()
    cache = json.loads((scene / "sfm/full-cache-ready.json").read_text())
    parser = json.loads((scene / "sfm/trainer-parser-ready.json").read_text())
    assert cache == result
    assert f"'{cache['status']}'" in worker and f"'{parser['status']}'" in worker
    assert cache["training_ram_budget_bytes"] < 2**30
    assert (cache["training_views"], cache["evaluation_views"]) == (2, 1)
    assert [parser["splits"][split]["cameras"] for split in ("train", "val")] == [2, 1]
    binding = stage.cache.cache_binding(scene, model)
    assert records[0]["binding"] == binding
    assert (
        cache["verified_source_inventory_sha256"]
        == binding["verified_source_inventory_sha256"]
    )
    assert json.loads(
        (scene / cache["training_cache_directory"] / "ready.json").read_text()
    ) == {"binding": binding}
    assert [path.name for path in scene.iterdir() if "pending" in path.name] == []
    assert calls["setup"] == [
        {"device": "cpu", "test_mode": "val", "world_size": 1, "local_rank": 0}
    ]
    assert stage.calls == {"cv2": [1], "threads": [2]}
    assert stage.native.ThreadPoolExecutor(max_workers=64)._max_workers == 2


def test_prepare_does_not_replace_an_existing_receipt(stage, tmp_path):
    """Stop before decoding when a receipt of an earlier cache exists."""
    scene, model = _scene(tmp_path, stage)
    (scene / "sfm/full-cache-ready.json").write_text("{}")
    config, calls = _config(scene, stage)
    with pytest.raises(FileExistsError, match="full-cache-ready.json"):
        stage.module.prepare(scene, model, config, workers=2, host_memory_bytes=2**30)
    assert calls["setup"] == []


@pytest.mark.parametrize(
    ("relative", "message"),
    [
        ("manifest.json", "manifest.json"),
        ("sfm/registered/images.bin", "model file images.bin"),
        ("input/images/b.jpg", "image b.jpg"),
        ("input/masks/c.png", "loss mask c.png"),
    ],
)
def test_prepare_stops_on_a_source_without_its_recorded_hash(
    stage, tmp_path, relative, message
):
    """Check each recorded source hash before the native parser and decoder run."""
    scene, model = _scene(tmp_path, stage)
    config, calls = _config(scene, stage)
    with (scene / relative).open("ab") as stream:
        stream.write(b"\n ")
    with pytest.raises(ValueError, match=message):
        stage.module.prepare(scene, model, config, workers=2, host_memory_bytes=2**30)
    assert calls["setup"] == []
    assert not (scene / "sfm/trainer-parser-ready.json").exists()


def test_prepare_removes_the_pending_cache_when_the_save_fails(stage, tmp_path):
    """Leave no cache folder and no receipt when the exact round trip fails."""
    scene, model = _scene(tmp_path, stage)
    config, _ = _config(scene, stage)

    def save(manager, destination, binding):
        destination.mkdir()
        raise AssertionError("round trip")

    with pytest.raises(AssertionError, match="round trip"):
        stage.module.prepare(
            scene, model, config, workers=2, host_memory_bytes=2**30, save=save
        )
    assert sorted(path.name for path in scene.iterdir()) == [
        "expected-images.json",
        "input",
        "inputs-ready.json",
        "manifest.json",
        "sfm",
    ]
    assert sorted(path.name for path in (scene / "sfm").iterdir()) == ["registered"]


def test_prepare_refuses_a_budget_that_the_gpu_worker_would_refuse(stage, tmp_path):
    """Fail on the CPU worker when the cache budget is not below the GPU worker's memory."""
    scene, model = _scene(tmp_path, stage)
    config, _ = _config(scene, stage)
    records: list = []
    with pytest.raises(MemoryError, match="is not below"):
        stage.module.prepare(
            scene, model, config, workers=2, host_memory_bytes=2**20, save=_save(records)
        )
    assert records == []


def test_prepare_requires_uint8_images_cached_on_the_cpu(stage, tmp_path):
    """Refuse trainer arguments whose cache the GPU entrypoint cannot load."""
    scene, model = _scene(tmp_path, stage)
    config, calls = _config(scene, stage)
    config.pipeline.datamanager.cache_images = "gpu"
    with pytest.raises(ValueError, match="uint8 images on the CPU"):
        stage.module.prepare(scene, model, config, workers=2, host_memory_bytes=2**30)
    assert calls["setup"] == []


@pytest.mark.parametrize("total", [0, 12])
def test_prepare_refuses_an_empty_or_full_loss_mask(stage, tmp_path, total):
    """Keep the mask check of the hand-run Jobs: each loss mask is partial."""
    scene, model = _scene(tmp_path, stage)
    config, _ = _config(scene, stage, mask_total=total)
    with pytest.raises(ValueError, match="empty or full"):
        stage.module.prepare(scene, model, config, workers=2, host_memory_bytes=2**30)


def test_downscale_writes_only_the_missing_views(stage, tmp_path):
    """Downscale before the native parser, which asks on the terminal, and keep each copy."""
    scene, _ = _scene(tmp_path, stage)
    config, calls = _config(scene, stage, factor=2)
    kept = scene / "input/images_2/a.jpg"
    kept.parent.mkdir(parents=True)
    kept.write_bytes(b"kept")
    manifest = json.loads((scene / "manifest.json").read_text())
    stage.module.downscale_missing_views(
        config.pipeline.datamanager.dataparser, scene, manifest
    )
    assert calls["downscale"] == [["b.jpg", "c.jpg"]]
    assert kept.read_bytes() == b"kept"
    assert sorted(path.name for path in kept.parent.iterdir()) == ["a.jpg", "b.jpg", "c.jpg"]


def test_the_gpu_entrypoint_checks_the_binding_that_the_stage_saves():
    """Build the GPU binding with the stage's own function, so the two cannot drift apart."""
    source = (RUNTIME / "shared_cached_entrypoint.py").read_text()
    assert "binding = cache_binding(scene, model)" in source
    assert "install_native_cache_loader(scene / cache" in source
    assert "hashlib" not in source
