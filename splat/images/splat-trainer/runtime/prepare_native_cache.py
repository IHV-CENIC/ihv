"""Write the native CPU training cache of one qualified scene, and the two trainer receipts.

Usage: python3 /opt/splat/scripts/patch_torch_cpp_extension.py &&
  python3 -u /opt/splat/runtime/prepare_native_cache.py

Run it in a CPU worker of the trainer runtime image, before the GPU worker of the same scene.
It reads the environment of that GPU worker, so the cache matches the worker's ``ns-train``
command:

- ``SCENE_DIR``: the scene folder, which ``inputs-ready.json`` qualifies.
- ``TRAIN_MODEL_RELATIVE``: the COLMAP model folder in the scene, often ``sfm/registered``.
- ``NS_METHOD`` and ``NS_TRAIN_ARGS``: the trainer method and its arguments. The arguments
  must cache uint8 images on the CPU.
- ``CACHE_THREADS``: the decode threads, 8 by default. Each thread uses one OpenCV thread.
- ``TRAIN_HOST_MEMORY_BYTES``: the host memory of the GPU worker, 32 GiB by default. The stage
  fails when the cache budget is not below it, because the GPU worker would refuse the cache.

The stage checks the recorded hashes of the manifest, model files, images and loss masks before
it decodes, before it saves and after it saves. ``save_native_cache`` writes the uint8 tensors
of each split and checks an exact round trip. The cache goes into a pending folder that becomes
``training-cache-v3`` only after that check. Then the stage writes the receipts
``trainer-parser-ready.json`` and, last, ``full-cache-ready.json`` beside the model folder. The
GPU worker requires both. The stage refuses to start when any of these outputs exists.
"""

from __future__ import annotations

from collections.abc import Callable
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import shutil
import time
from typing import Any
import uuid

import torch  # type: ignore[import-not-found]

from common.io.file_hashes import sha256_file
from prepared_cache import cache_binding, save_native_cache, source_inventory_sha256

QUALIFIED = "shared_pose_direction_geometry_and_sources_qualified"
PARSER_READY = "native_training_input_ready"
CACHE_READY = "training_image_cache_qualified_without_gpu_or_page_locking"
CACHE_DIRECTORY = "training-cache-v3"
DEFAULT_HOST_MEMORY_BYTES = 32 * 2**30


def train_arguments(method: str, scene: Path, text: str) -> list[str]:
    """Return the ``ns-train`` arguments that set up the data manager of the GPU worker.

    ``run_nerfstudio_training`` reads ``NS_TRAIN_ARGS`` with ``read -r -a``. That takes the
    first line and splits it at spaces and tabs, without quote handling. This function does the
    same.
    """
    line = text.split("\n", 1)[0]
    return [
        method,
        "--data",
        str(scene),
        *[word for word in re.split(r"[ \t]+", line) if word],
    ]


def trainer_config(method: str, scene: Path, text: str) -> Any:
    """Parse the worker's trainer arguments into the native Nerfstudio trainer config."""
    import tyro  # type: ignore[import-not-found]
    from nerfstudio.configs.method_configs import (  # type: ignore[import-not-found]
        AnnotatedBaseConfigUnion,
    )

    config = tyro.cli(AnnotatedBaseConfigUnion, args=train_arguments(method, scene, text))
    # nerfstudio.scripts.train gives --data to the data manager, and the manager to its parser.
    config.pipeline.datamanager.data = config.data
    config.pipeline.datamanager.dataparser.data = config.data
    return config


def verify_sources(
    scene: Path,
    model: Path,
    expected: dict[str, Any],
    manifest: dict[str, Any],
    *,
    images: Path,
    masks: Path | None,
) -> None:
    """Check the manifest, model files, images and loss masks against their recorded hashes.

    Args:
        scene: The scene folder.
        model: The COLMAP model folder.
        expected: The ``inputs-ready.json`` receipt of the scene.
        manifest: The scene manifest, with one row for each source frame.
        images: The image folder of the parser, relative to the scene.
        masks: The loss mask folder of the parser, relative to the scene, or None.

    Raises:
        ValueError: If a file does not have its recorded hash.
    """
    if sha256_file(scene / "manifest.json") != expected["manifest_sha256"]:
        raise ValueError("manifest.json does not match inputs-ready.json")
    for name, record in expected["model_files"].items():
        if sha256_file(model / name) != record["sha256"]:
            raise ValueError(f"model file {name} does not match inputs-ready.json")
    for frame in manifest["frames"]:
        if sha256_file(scene / images / frame["image"]) != frame["sha256"]:
            raise ValueError(f"image {frame['image']} does not match the manifest")
        if masks is not None:
            mask = (scene / masks / frame["image"]).with_suffix(".png")
            if sha256_file(mask) != frame["mask_sha256"]:
                raise ValueError(f"loss mask {mask.name} does not match the manifest")


def downscale_missing_views(dataparser: Any, scene: Path, manifest: dict[str, Any]) -> None:
    """Write each downscaled view that the parser reads and that does not exist yet.

    The native parser asks on the terminal before it downscales, so the stage does it first.
    A factor of 1 needs no downscaled views.
    """
    factor = dataparser.downscale_factor or 1
    if factor <= 1:
        return
    parent = scene / dataparser.images_path
    target = parent.parent / f"{parent.name}_{factor}"

    def output(path: Path) -> Path:
        return target / path.relative_to(parent)

    paths = [parent / frame["image"] for frame in manifest["frames"]]
    missing = [path for path in paths if not output(path).is_file()]
    if missing:
        rounding = dataparser.downscale_rounding_mode
        dataparser.setup()._downscale_images(missing, output, factor, rounding)
    if not all(output(path).is_file() for path in paths):
        raise RuntimeError(f"the parser did not write every view at factor {factor}")


def parser_receipt(dataparser: Any, expected: dict[str, Any]) -> dict[str, Any]:
    """Run the native parser on both splits and return the ``trainer-parser-ready`` receipt."""
    parser = dataparser.setup()
    result: dict[str, Any] = {"status": PARSER_READY, "splits": {}}
    for split, name in (("train", "train"), ("val", "eval")):
        outputs = parser.get_dataparser_outputs(split=split)
        if (
            not len(outputs.cameras)
            == len(outputs.image_filenames)
            == expected["splits"][name]
        ):
            raise ValueError(
                f"the parser gave a {split} split that inputs-ready.json does not"
            )
        if not all(Path(path).is_file() for path in outputs.image_filenames):
            raise FileNotFoundError(f"the parser named a missing {split} image")
        names = "\n".join(str(path) for path in outputs.image_filenames)
        result["splits"][split] = {
            "cameras": len(outputs.cameras),
            "image_names_sha256": hashlib.sha256(names.encode()).hexdigest(),
        }
    return result


def limit_cpu_decoding(workers: int) -> None:
    """Bound the native decode threads, and keep the CPU tensors unpinned.

    Nerfstudio sizes its thread pool from the node, not from the container. Page locking needs
    the GPU driver, so the GPU worker pins the images when it loads the cache.
    """
    import cv2
    import nerfstudio.data.datamanagers.full_images_datamanager as native  # type: ignore[import-not-found]

    cv2.setNumThreads(1)
    torch.set_num_threads(workers)
    torch.Tensor.pin_memory = lambda self, *args, **kwargs: self

    class BoundedPool(concurrent.futures.ThreadPoolExecutor):
        """Give the native data manager at most ``workers`` threads."""

        def __init__(self, max_workers=None, *args, **kwargs):
            super().__init__(min(max_workers or workers, workers), *args, **kwargs)

    # The data manager module imports this name directly, so only its copy changes.
    native.ThreadPoolExecutor = BoundedPool


def peak_resident_kib() -> int:
    """Return the peak resident memory of this process in KiB, as Linux reports it."""
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss


def check_rows(rows: list[dict[str, Any]], *, masks: bool) -> None:
    """Check that every cached image is uint8, and that each loss mask is partial."""
    if not all(row["image"].dtype == torch.uint8 for row in rows):
        raise TypeError("a cached image is not uint8")
    if masks:
        for row in rows:
            mask = row.get("mask")
            if mask is None or mask.dtype != torch.bool:
                raise ValueError("a cached view has no boolean loss mask")
            if not 0 < int(mask.sum()) < mask.numel():
                raise ValueError("a cached loss mask is empty or full")


def prepare(
    scene: Path,
    model: Path,
    config: Any,
    *,
    workers: int,
    host_memory_bytes: int,
    save: Callable[[Any, Path, dict[str, Any]], Any] = save_native_cache,
) -> dict[str, Any]:
    """Cache the training and evaluation views of one scene, and write both receipts.

    Args:
        scene: The scene folder, with ``inputs-ready.json`` and ``manifest.json``.
        model: The COLMAP model folder. The receipts go into its parent folder.
        config: The native trainer config from ``trainer_config``.
        workers: The decode threads.
        host_memory_bytes: The GPU worker's host memory. The cache budget must be below it.
        save: The cache writer. Tests replace it.

    Returns:
        The ``full-cache-ready.json`` receipt.
    """
    outputs = [
        scene / CACHE_DIRECTORY,
        model.parent / "trainer-parser-ready.json",
        model.parent / "full-cache-ready.json",
    ]
    if existing := [str(path) for path in outputs if path.exists()]:
        raise FileExistsError(f"the cache stage does not replace {', '.join(existing)}")
    expected = json.loads((scene / "inputs-ready.json").read_text())
    if expected["status"] != QUALIFIED:
        raise ValueError(f"inputs-ready.json has status {expected['status']!r}")
    manifest = json.loads((scene / "manifest.json").read_text())
    datamanager = config.pipeline.datamanager
    if datamanager.cache_images != "cpu" or datamanager.cache_images_type != "uint8":
        raise ValueError("NS_TRAIN_ARGS must cache uint8 images on the CPU")
    dataparser = datamanager.dataparser
    masks = dataparser.masks_path

    def verify() -> None:
        verify_sources(
            scene, model, expected, manifest, images=dataparser.images_path, masks=masks
        )

    verify()
    print("Recorded source image and model hashes verified before native decoding", flush=True)
    if torch.cuda.is_available():
        raise RuntimeError("the cache stage runs on a CPU worker")
    downscale_missing_views(dataparser, scene, manifest)
    parser_ready = parser_receipt(dataparser, expected)
    print(json.dumps(parser_ready), flush=True)
    limit_cpu_decoding(workers)

    from nerfstudio.data.datamanagers.full_images_datamanager import (
        FullImageDatamanager,
    )

    start = time.monotonic()
    manager = datamanager.setup(device="cpu", test_mode="val", world_size=1, local_rank=0)
    if not isinstance(manager, FullImageDatamanager):
        raise TypeError(f"the data manager is {type(manager).__name__}, not full images")
    train, evaluation = manager.cached_train, manager.cached_eval
    if (len(train), len(evaluation)) != (
        expected["splits"]["train"],
        expected["splits"]["eval"],
    ):
        raise ValueError("the cache does not hold the views of inputs-ready.json")
    check_rows(train + evaluation, masks=masks is not None)
    if masks is not None:
        coverage = {
            "phase": "native_loss_masks_verified",
            "train": [float(row["mask"].float().mean()) for row in train],
            "eval": [float(row["mask"].float().mean()) for row in evaluation],
        }
        print(json.dumps(coverage), flush=True)
    peak = peak_resident_kib()
    cache_bytes = sum(row["image"].numel() * row["image"].element_size() for row in train)
    cache_bytes += sum(
        row["image"].numel() * row["image"].element_size() for row in evaluation
    )
    result: dict[str, Any] = {
        "status": CACHE_READY,
        "training_views": len(train),
        "evaluation_views": len(evaluation),
        "dtype": "uint8",
        "maximum_resident_memory_kib": peak,
        "elapsed_seconds": time.monotonic() - start,
        "cache_bytes": cache_bytes,
        "gpu_page_locking": "native GPU driver required",
        "decode_workers": workers,
        "opencv_threads_per_worker": 1,
        "training_ram_budget_bytes": int((peak * 1024 + cache_bytes) * 1.25),
    }
    if result["training_ram_budget_bytes"] >= host_memory_bytes:
        raise MemoryError(
            f"the cache budget {result['training_ram_budget_bytes']} bytes is not below "
            f"the GPU worker's {host_memory_bytes} bytes"
        )
    verify()
    binding = cache_binding(scene, model)
    pending = scene / f".{CACHE_DIRECTORY}.pending-{uuid.uuid4().hex[:8]}"
    try:
        save(manager, pending, binding)
        verify()
        pending.rename(scene / CACHE_DIRECTORY)
    except BaseException:
        shutil.rmtree(pending, ignore_errors=True)
        raise
    result.update(
        image_downscale_factor=dataparser.downscale_factor,
        training_cache_directory=CACHE_DIRECTORY,
        verified_source_inventory_sha256=source_inventory_sha256(manifest),
    )
    outputs[1].write_text(json.dumps(parser_ready, indent=2) + "\n")
    outputs[2].write_text(json.dumps(result, indent=2) + "\n")
    return result


def main() -> int:
    """Cache the scene that the worker environment names, and print the cache receipt."""
    scene = Path(os.environ["SCENE_DIR"])
    model = scene / os.environ["TRAIN_MODEL_RELATIVE"]
    method = os.environ.get("NS_METHOD", "splatfacto")
    config = trainer_config(method, scene, os.environ.get("NS_TRAIN_ARGS", ""))
    result = prepare(
        scene,
        model,
        config,
        workers=int(os.environ.get("CACHE_THREADS", "8")),
        host_memory_bytes=int(
            os.environ.get("TRAIN_HOST_MEMORY_BYTES", str(DEFAULT_HOST_MEMORY_BYTES))
        ),
    )
    print(json.dumps(result), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
