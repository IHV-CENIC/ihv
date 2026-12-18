"""Write a binary sky mask for each view of one ground patch, before the binding stage.

Usage: python3 sky_mask_prepare.py IMAGES EXPECTED OUTPUT WEIGHTS [--threshold 0.5]
  [--input-size 630] [--min-sky-fraction 0.002] [--max-sky-fraction 0.65]

The runtime image has no Depth Anything 3. Run this script in the sky worker image
``splat-trainer@sha256:b4258939``, which keeps DA3 and its weights in
``/opt/splat/sky-foundation``. Put ``$root/da3/src`` and ``$root/vendor`` on ``PYTHONPATH``
and set ``HF_HUB_OFFLINE=1``.
EXPECTED is the JSON list of expected-image rows, each with ``name`` and ``split``. The model
reads each view resized to ``--input-size`` square. Its sky probability becomes a score from 0
to 255, and the score map returns to the view size. A pixel is sky when its score is at least
``round(threshold * 255)``. These are the steps of the December 15 DA3 0.50 masks.
The output holds ``sky/`` and ``scores/`` PNGs per view and a ``ready.json`` that records the
SHA-256 of each view and mask. The binding stage checks the receipt, removes the sky from each
loss mask, and writes the overlay that ``sky_losses.read_overlay`` reads. The script writes
into a pending folder and renames it, so a failed run leaves no output.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Mapping, Sequence
import contextlib
import json
import os
from pathlib import Path
import shutil
from typing import Any
import uuid

import numpy as np
from PIL import Image

from common.io.file_hashes import sha256_file

MODEL = "da3metric-large"
READY_STATUS = "sky_masks_inferred"


def sky_scores(rgb: Image.Image, predict: Callable[[Image.Image], np.ndarray], size: int):
    """Return the 0 to 255 sky score of each view pixel."""
    sky = np.asarray(predict(rgb.resize((size, size), Image.Resampling.BICUBIC)))
    if sky.shape != (size, size):
        raise ValueError(f"the model gave sky of shape {sky.shape}, not {(size, size)}")
    scores = Image.fromarray(np.uint8(np.clip(sky, 0, 1) * 255 + 0.5))
    return np.asarray(scores.resize(rgb.size, Image.Resampling.BILINEAR))


def prepare(
    images: Path,
    rows: Sequence[Mapping[str, Any]],
    output: Path,
    predict: Callable[[Image.Image], np.ndarray],
    *,
    input_size: int,
    threshold: float,
    model: str,
    model_sha256: str,
    sky_fraction: tuple[float, float],
) -> dict[str, Any]:
    """Write the sky mask of each view and the receipt that binds them to the views."""
    output = Path(output)
    if output.exists():
        raise FileExistsError(output)
    pending = output.with_name(f".{output.name}.pending-{uuid.uuid4().hex[:8]}")
    pending.mkdir(parents=True)
    try:
        cut = round(threshold * 255)
        records = []
        for index, row in enumerate(rows, 1):
            name = row["name"]
            view = Path(images) / name
            with Image.open(view) as image:
                scores = sky_scores(image.convert("RGB"), predict, input_size)
            binary = np.where(scores >= cut, 255, 0).astype(np.uint8)
            files = {}
            for folder, pixels in (("sky", binary), ("scores", scores)):
                path = (pending / folder / name).with_suffix(".png")
                path.parent.mkdir(parents=True, exist_ok=True)
                Image.fromarray(pixels).save(path)
                files[folder] = path
            records.append(
                {
                    "image": name,
                    "split": row["split"],
                    "image_sha256": sha256_file(view),
                    "sky": files["sky"].relative_to(pending).as_posix(),
                    "sha256": sha256_file(files["sky"]),
                    "scores": files["scores"].relative_to(pending).as_posix(),
                    "sky_pixels": int(np.count_nonzero(binary)),
                    "pixels": int(binary.size),
                }
            )
            if index % 16 == 0 or index == len(rows):
                print(f"SKY_MASK_VIEWS {index}/{len(rows)}", flush=True)
        train = [record for record in records if record["split"] == "train"]
        if not train:
            raise ValueError("no training view to mask")
        fraction = sum(r["sky_pixels"] for r in train) / sum(r["pixels"] for r in train)
        low, high = sky_fraction
        if not low <= fraction <= high:
            raise ValueError(f"training sky fraction {fraction:.4f} is outside {low}..{high}")
        proof = {
            "status": READY_STATUS,
            "model": model,
            "model_sha256": model_sha256,
            "threshold": threshold,
            "input_size": input_size,
            "train_sky_fraction": fraction,
            "frames": records,
        }
        (pending / "ready.json").write_text(json.dumps(proof, indent=2) + "\n")
        pending.rename(output)
    except BaseException:
        shutil.rmtree(pending, ignore_errors=True)
        raise
    summary = {"views": len(records), "train_sky_fraction": round(fraction, 4)}
    print("SKY_MASKS_PREPARED", json.dumps(summary), flush=True)
    return proof


def da3_sky_predictor(weights: Path) -> Callable[[Image.Image], np.ndarray]:
    """Load DA3 Metric Large and return a per-image sky probability predictor."""
    import torch  # type: ignore[import-not-found]
    import torchvision.transforms.functional as tv  # type: ignore[import-not-found]
    from depth_anything_3.cfg import create_object, load_config  # type: ignore[import-not-found]
    from depth_anything_3.registry import MODEL_REGISTRY  # type: ignore[import-not-found]
    from safetensors.torch import load_file  # type: ignore[import-not-found]

    model = create_object(load_config(MODEL_REGISTRY[MODEL]))
    state = load_file(weights / "model.safetensors")
    model.load_state_dict({key.removeprefix("model."): value for key, value in state.items()})
    del state
    # PyTorch counts the cores of the host, not the limit of the container.
    device = "cuda" if torch.cuda.is_available() else "cpu"
    if device == "cpu":
        torch.set_num_threads(int(os.environ.get("DA3_THREADS", "1")))
    print(f"DA3_DEVICE {device} threads {torch.get_num_threads()}", flush=True)
    model = model.to(device).eval()

    def predict(rgb: Image.Image) -> np.ndarray:
        tensor = tv.normalize(tv.to_tensor(rgb), [0.485, 0.456, 0.406], [0.229, 0.224, 0.225])
        autocast = (
            torch.autocast("cuda", dtype=torch.float16)
            if device == "cuda"
            else contextlib.nullcontext()
        )
        with torch.inference_mode(), autocast:
            prediction = model(tensor[None, None].to(device))
        if "sky" not in prediction:
            raise ValueError(f"DA3 gave no sky, only {sorted(prediction)}")
        width, height = rgb.size
        return prediction["sky"].float().reshape(height, width).cpu().numpy()

    return predict


def main() -> int:
    """Run DA3 sky inference on the expected views of one patch."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", type=Path, help="source view folder")
    parser.add_argument("expected", type=Path, help="JSON list of expected-image rows")
    parser.add_argument("output", type=Path, help="new output folder")
    parser.add_argument("weights", type=Path, help="folder with model.safetensors")
    parser.add_argument("--threshold", type=float, default=0.5)
    parser.add_argument("--input-size", type=int, default=630)
    parser.add_argument("--min-sky-fraction", type=float, default=0.002)
    parser.add_argument("--max-sky-fraction", type=float, default=0.65)
    args = parser.parse_args()
    prepare(
        args.images,
        json.loads(args.expected.read_text()),
        args.output,
        da3_sky_predictor(args.weights),
        input_size=args.input_size,
        threshold=args.threshold,
        model=MODEL,
        model_sha256=sha256_file(args.weights / "model.safetensors"),
        sky_fraction=(args.min_sky_fraction, args.max_sky_fraction),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
