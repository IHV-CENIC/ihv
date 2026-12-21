"""Reuse native Nerfstudio decoded/undistorted caches across CPU and GPU allocations."""

import gc
import hashlib
import json
from pathlib import Path
import time

import torch  # type: ignore[import-not-found]

from common.io.file_hashes import sha256_file


def source_inventory_sha256(manifest):
    """Return the SHA-256 of the manifest's source images and their recorded hashes."""
    inventory = [{"image": f["image"], "sha256": f["sha256"]} for f in manifest["frames"]]
    text = json.dumps(inventory, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def cache_binding(scene, model):
    """Return the binding that ties a saved cache to its scene inputs and COLMAP model.

    The CPU cache stage saves this value in the cache's ``ready.json``. The GPU entrypoint
    computes it again and loads the cache only when the two values are equal.
    """
    scene = Path(scene)
    manifest = json.loads((scene / "manifest.json").read_text())
    return {
        "verified_source_inventory_sha256": source_inventory_sha256(manifest),
        "manifest_sha256": sha256_file(scene / "manifest.json"),
        "evaluation_sha256": sha256_file(scene / "expected-images.json"),
        "model": {p.name: sha256_file(p) for p in sorted(Path(model).glob("*.bin"))},
    }


def save_native_cache(manager, destination, binding):
    destination = Path(destination)
    destination.mkdir(exist_ok=False, parents=True)
    receipt = {"binding": binding, "splits": {}, "torch": torch.__version__}
    for split, prop in [("train", "cached_train"), ("eval", "cached_eval")]:
        data = getattr(manager, prop)
        dataset = manager.train_dataset if split == "train" else manager.eval_dataset
        assert all(
            row["image"].dtype == torch.uint8 and row["image"].device.type == "cpu"
            for row in data
        )
        shards = []
        for first in range(0, len(data), 64):
            path = destination / f"{split}-{first:06d}.pt"
            rows = data[first : first + 64]
            torch.save(rows, path)
            # Exact roundtrip against the native output, including optional masks/depth.
            restored = torch.load(path, map_location="cpu")
            assert len(restored) == len(rows)
            for a, b in zip(rows, restored):
                assert a.keys() == b.keys()
                assert all(
                    torch.equal(a[k], b[k]) if isinstance(a[k], torch.Tensor) else a[k] == b[k]
                    for k in a
                )
            shards.append(
                {
                    "file": path.name,
                    "sha256": sha256_file(path),
                    "images": len(rows),
                    "bytes": path.stat().st_size,
                }
            )
            del restored
        camera_file = destination / (split + "-cameras.pt")
        torch.save(dataset.cameras, camera_file)
        receipt["splits"][split] = {
            "images": len(data),
            "image_filenames": [str(path) for path in dataset.image_filenames],
            "shards": shards,
            "camera_file": camera_file.name,
            "camera_sha256": sha256_file(camera_file),
            "image_bytes": sum(
                row["image"].numel() * row["image"].element_size() for row in data
            ),
        }
        del manager.__dict__[prop]
        del data
        gc.collect()
    receipt["status"] = "native_cpu_cache_saved_and_exact_roundtrip_verified"
    (destination / "ready.json").write_text(json.dumps(receipt, indent=2) + "\n")
    return receipt


def install_native_cache_loader(destination, expected_binding, *, pin_memory=True):
    """Replace the Nerfstudio image cache with the verified shards saved on CPU.

    Each load logs one ``native_cache_load`` record. ``hash_seconds`` reads and hashes the
    shard files, ``read_seconds`` deserializes them, usually from the page cache, and
    ``pin_seconds`` page-locks the images. ``setup_seconds_before_load`` runs from this call
    to the load, so for the first split it covers the parser and the dataset setup.
    ``parser_calls`` and ``parser_seconds`` count the Nerfstudio parser calls since this call,
    so a run can tell the parser time apart from the rest of that setup.
    """
    installed_at = time.monotonic()
    from nerfstudio.data.datamanagers.full_images_datamanager import (  # type: ignore[import-not-found]
        FullImageDatamanager,
    )
    from nerfstudio.data.dataparsers.base_dataparser import (  # type: ignore[import-not-found]
        DataParser,
    )

    parser = {"parser_calls": 0, "parser_seconds": 0.0}
    # Wrap the original method, so a second install does not time each call twice.
    outputs = getattr(
        DataParser.get_dataparser_outputs, "__wrapped__", DataParser.get_dataparser_outputs
    )

    def timed_outputs(self, *args, **kwargs):
        mark = time.monotonic()
        try:
            return outputs(self, *args, **kwargs)
        finally:
            parser["parser_calls"] += 1
            parser["parser_seconds"] += time.monotonic() - mark

    timed_outputs.__wrapped__ = outputs
    DataParser.get_dataparser_outputs = timed_outputs

    destination = Path(destination)
    receipt = json.loads((destination / "ready.json").read_text())
    assert receipt["status"] == "native_cpu_cache_saved_and_exact_roundtrip_verified"
    assert receipt["binding"] == expected_binding

    def load(self, split, cache_images_device):
        started = time.monotonic()
        assert cache_images_device == "cpu" and self.config.cache_images_type == "uint8"
        saved = receipt["splits"][split]
        dataset = self.train_dataset if split == "train" else self.eval_dataset
        assert [str(path) for path in dataset.image_filenames] == saved["image_filenames"]
        cameras_path = destination / saved["camera_file"]
        assert sha256_file(cameras_path) == saved["camera_sha256"]
        cameras = torch.load(cameras_path, map_location="cpu")
        # Keep the native camera object shared by parser outputs and dataset; restore its
        # post-undistortion values exactly, including the changed image dimensions.
        dataset.cameras.__dict__.update(cameras.__dict__)
        result = []
        seconds = {"hash_seconds": 0.0, "read_seconds": 0.0, "pin_seconds": 0.0}
        for shard in saved["shards"]:
            path = destination / shard["file"]
            mark = time.monotonic()
            assert path.stat().st_size == shard["bytes"]
            assert sha256_file(path) == shard["sha256"]
            seconds["hash_seconds"] += time.monotonic() - mark
            mark = time.monotonic()
            rows = torch.load(path, map_location="cpu")
            seconds["read_seconds"] += time.monotonic() - mark
            assert len(rows) == shard["images"]
            if pin_memory:
                mark = time.monotonic()
                for row in rows:
                    row["image"] = row["image"].pin_memory()
                    if "mask" in row:
                        row["mask"] = row["mask"].pin_memory()
                seconds["pin_seconds"] += time.monotonic() - mark
            result.extend(rows)
        assert len(result) == len(dataset) == saved["images"]
        self.train_cameras = self.train_dataset.cameras
        print("Reused verified native", split, "cache:", len(result), "images", flush=True)
        record = {
            "split": split,
            "images": len(result),
            "shards": len(saved["shards"]),
            "bytes": sum(shard["bytes"] for shard in saved["shards"]),
            "pinned": pin_memory,
            "setup_seconds_before_load": started - installed_at,
            **parser,
            **seconds,
            "total_seconds": time.monotonic() - started,
        }
        print(json.dumps({"native_cache_load": record}), flush=True)
        return result

    FullImageDatamanager._load_images = load
