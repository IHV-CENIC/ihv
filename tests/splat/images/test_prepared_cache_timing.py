"""Report the hash, read and pin time of the verified native cache load in the trainer."""

import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import types

import pytest

ROOT = Path(__file__).resolve().parents[3]


class _Tensor:
    """Stand in for a CPU uint8 image tensor and count the pin calls."""

    pinned = 0

    def pin_memory(self):
        type(self).pinned += 1
        return self


class _Cameras:
    def __init__(self, width):
        self.width = width


class _Dataset:
    """Stand in for a Nerfstudio dataset with its image list and camera object."""

    def __init__(self, image_filenames):
        self.image_filenames = image_filenames
        self.cameras = _Cameras(width=1280)

    def __len__(self):
        return len(self.image_filenames)


@pytest.fixture
def cache(tmp_path, monkeypatch):
    """Load the image cache module with stand-ins for torch and the Nerfstudio manager."""
    shard = tmp_path / "train-000000.pt"
    shard.write_bytes(b"two rows")
    cameras = tmp_path / "train-cameras.pt"
    cameras.write_bytes(b"cameras")

    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    receipt = {
        "status": "native_cpu_cache_saved_and_exact_roundtrip_verified",
        "binding": {"model": "m"},
        "splits": {
            "train": {
                "images": 2,
                "image_filenames": ["a.jpg", "b.jpg"],
                "shards": [
                    {"file": shard.name, "sha256": sha(shard), "images": 2, "bytes": 8}
                ],
                "camera_file": cameras.name,
                "camera_sha256": sha(cameras),
            }
        },
    }
    (tmp_path / "ready.json").write_text(json.dumps(receipt))

    def load(path, map_location):
        assert map_location == "cpu"
        if Path(path).name == cameras.name:
            return _Cameras(width=640)
        return [{"image": _Tensor()}, {"image": _Tensor()}]

    manager_module = types.ModuleType("nerfstudio.data.datamanagers.full_images_datamanager")
    manager_module.FullImageDatamanager = type("FullImageDatamanager", (), {})
    parser_module = types.ModuleType("nerfstudio.data.dataparsers.base_dataparser")

    class DataParser:
        def get_dataparser_outputs(self, split="train", **kwargs):
            return {"split": split, **kwargs}

    parser_module.DataParser = DataParser
    monkeypatch.setitem(
        sys.modules, "nerfstudio.data.dataparsers.base_dataparser", parser_module
    )
    monkeypatch.setitem(sys.modules, "torch", types.SimpleNamespace(load=load))
    monkeypatch.setitem(
        sys.modules, "nerfstudio.data.datamanagers.full_images_datamanager", manager_module
    )
    path = ROOT / "splat/images/splat-trainer/runtime/prepared_cache.py"
    spec = importlib.util.spec_from_file_location("image_prepared_cache", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.install_native_cache_loader(tmp_path, {"model": "m"})
    manager = types.SimpleNamespace(
        config=types.SimpleNamespace(cache_images_type="uint8"),
        train_dataset=_Dataset(["a.jpg", "b.jpg"]),
        eval_dataset=None,
        module=module,
        destination=tmp_path,
    )
    return manager_module.FullImageDatamanager, manager


def test_cache_load_reports_hash_read_and_pin_time_apart(cache, capsys):
    """A guarded run can tell shard hashing, deserialization and page locking apart."""
    loader_class, manager = cache
    _Tensor.pinned = 0
    rows = loader_class._load_images(manager, "train", "cpu")
    assert len(rows) == 2
    assert _Tensor.pinned == 2
    assert manager.train_dataset.cameras.width == 640
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines() if "{" in line]
    [record] = [line["native_cache_load"] for line in lines if "native_cache_load" in line]
    assert {key: record[key] for key in ("split", "images", "shards", "bytes", "pinned")} == {
        "split": "train",
        "images": 2,
        "shards": 1,
        "bytes": 8,
        "pinned": True,
    }
    for key in ("setup_seconds_before_load", "hash_seconds", "read_seconds", "pin_seconds"):
        assert record[key] >= 0
    assert record["total_seconds"] >= record["hash_seconds"] + record["read_seconds"]


def test_cache_load_reports_the_parser_time_before_it(cache, capsys):
    """A guarded run can tell the parser time apart from the rest of the setup."""
    loader_class, manager = cache
    parser = sys.modules["nerfstudio.data.dataparsers.base_dataparser"].DataParser()

    assert parser.get_dataparser_outputs("train") == {"split": "train"}
    assert parser.get_dataparser_outputs(split="test", scale=2) == {
        "split": "test",
        "scale": 2,
    }
    loader_class._load_images(manager, "train", "cpu")

    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines() if "{" in line]
    [record] = [line["native_cache_load"] for line in lines if "native_cache_load" in line]
    assert record["parser_calls"] == 2
    assert 0 <= record["parser_seconds"] <= record["setup_seconds_before_load"]


def test_a_second_install_times_each_parser_call_once(cache, capsys):
    """Wrap the original parser method, not an earlier wrapper, when the loader runs again."""
    loader_class, manager = cache
    manager.module.install_native_cache_loader(manager.destination, {"model": "m"})
    parser = sys.modules["nerfstudio.data.dataparsers.base_dataparser"].DataParser()

    parser.get_dataparser_outputs("train")
    loader_class._load_images(manager, "train", "cpu")

    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines() if "{" in line]
    [record] = [line["native_cache_load"] for line in lines if "native_cache_load" in line]
    assert record["parser_calls"] == 1
