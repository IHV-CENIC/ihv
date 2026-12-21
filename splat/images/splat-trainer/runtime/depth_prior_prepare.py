"""Write a DA3 depth prior overlay for the training views of one cached scene.

Usage: python3 depth_prior_prepare.py SCENE OUTPUT WEIGHTS [--image-root input/images]
  [--long-side 1008]

The runtime image has no Depth Anything 3. Run this script in the sky worker image
``splat-trainer@sha256:b4258939``, which keeps DA3 and its weights in
``/opt/splat/sky-foundation``. Put ``$root/da3/src`` and ``$root/vendor`` on ``PYTHONPATH``
and set ``HF_HUB_OFFLINE=1``.
Each view is resized to fit ``--long-side`` on the 14 px patch grid, with its aspect kept.
The output holds one float16 depth array per training view under ``depth/`` and a
``ready.json`` that ``depth_prior.read_overlay`` checks. The script writes into a new folder
and never replaces one.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
import json
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from common.io.file_hashes import sha256_file
from da3_model import MODEL, da3_predictor

PATCH = 14
READY_STATUS = "depth_prior_prepared"


def model_size(width: int, height: int, long_side: int) -> tuple[int, int]:
    """Return the model input size: the long side fitted, both sides on the patch grid."""
    scale = long_side / max(width, height)

    def snap(value: float) -> int:
        return max(1, int(value / PATCH + 0.5)) * PATCH

    return snap(width * scale), snap(height * scale)


def prepare(
    scene: Path,
    output: Path,
    predict: Callable[[Image.Image], np.ndarray],
    *,
    image_root: str,
    long_side: int,
    model: str,
    model_sha256: str,
) -> dict[str, Any]:
    """Write one depth array per training view and the receipt that binds them to the scene."""
    output.mkdir(parents=True, exist_ok=False)
    manifest = scene / "manifest.json"
    frames = [f for f in json.loads(manifest.read_text())["frames"] if f["split"] == "train"]
    records = []
    for index, frame in enumerate(frames, 1):
        with Image.open(scene / image_root / frame["image"]) as image:
            size = model_size(*image.size, long_side)
            rgb = image.convert("RGB").resize(size, Image.Resampling.BICUBIC)
        depth = np.asarray(predict(rgb), dtype=np.float32)
        if depth.shape != (size[1], size[0]):
            raise ValueError(f"the model gave depth of shape {depth.shape} for {size}")
        usable = depth[np.isfinite(depth) & (depth > 0)]
        if usable.size == 0:
            raise ValueError(f"the model gave no usable depth: {frame['image']}")
        path = (output / "depth" / frame["image"]).with_suffix(".npy")
        path.parent.mkdir(parents=True, exist_ok=True)
        np.save(path, depth.astype(np.float16))
        records.append(
            {
                "image": frame["image"],
                "split": "train",
                "depth": path.relative_to(output).as_posix(),
                "sha256": sha256_file(path),
                "minimum": float(usable.min()),
                "median": float(np.median(usable)),
                "maximum": float(usable.max()),
            }
        )
        if index % 16 == 0 or index == len(frames):
            print(f"DEPTH_PRIOR_VIEWS {index}/{len(frames)}", flush=True)
    proof = {
        "status": READY_STATUS,
        "model": model,
        "model_sha256": model_sha256,
        "manifest_sha256": sha256_file(manifest),
        "image_root": image_root,
        "long_side": long_side,
        "frames": records,
    }
    (output / "ready.json").write_text(json.dumps(proof, indent=2) + "\n")
    summary = {"views": len(records), "model": model}
    print("DEPTH_PRIOR_PREPARED", json.dumps(summary), flush=True)
    return proof


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("weights", type=Path)
    parser.add_argument("--image-root", default="input/images")
    parser.add_argument("--long-side", type=int, default=1008)
    args = parser.parse_args()
    prepare(
        args.scene,
        args.output,
        da3_predictor(args.weights, "depth"),
        image_root=args.image_root,
        long_side=args.long_side,
        model=MODEL,
        model_sha256=sha256_file(args.weights / "model.safetensors"),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
