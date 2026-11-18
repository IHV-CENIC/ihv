"""Mask moving people in prepared RGB views with the existing trainer's Torchvision stack."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

from common.io.file_hashes import sha256_file


def padded_person_boxes(
    prediction: dict[str, Any],
    *,
    width: int,
    height: int,
    score_threshold: float = 0.7,
    padding_fraction: float = 0.1,
) -> list[tuple[int, int, int, int]]:
    """Return bounded, exclusive pixel rectangles for COCO person detections."""
    if (
        width <= 0
        or height <= 0
        or not math.isfinite(score_threshold)
        or not 0 < score_threshold <= 1
        or not math.isfinite(padding_fraction)
        or not 0 <= padding_fraction <= 1
    ):
        raise ValueError("invalid person-mask dimensions, threshold or padding")
    rectangles = []
    for box, label, score in zip(
        prediction["boxes"], prediction["labels"], prediction["scores"], strict=True
    ):
        if int(label) != 1 or not math.isfinite(float(score)) or score < score_threshold:
            continue
        left, top, right, bottom = [float(value) for value in box]
        if not all(math.isfinite(v) for v in (left, top, right, bottom)):
            raise ValueError("person detector returned nonfinite coordinates")
        if right <= left or bottom <= top:
            raise ValueError("person detector returned an invalid rectangle")
        dx, dy = (right - left) * padding_fraction, (bottom - top) * padding_fraction
        bounds = (
            max(0, math.floor(left - dx)),
            max(0, math.floor(top - dy)),
            min(width, math.ceil(right + dx)),
            min(height, math.ceil(bottom + dy)),
        )
        if bounds[0] < bounds[2] and bounds[1] < bounds[3]:
            rectangles.append(bounds)
    return rectangles


def prepare_person_masks(
    images: Path,
    output: Path,
    *,
    weights: Path,
    weights_sha256: str,
    score_threshold: float = 0.7,
    padding_fraction: float = 0.1,
    threads: int = 4,
) -> dict[str, Any]:
    """Write white-static masks for COLMAP and Nerfstudio, with per-image evidence.

    The weights are staged and pinned upstream. This function never downloads models.
    COLMAP uses image.jpg.png; Nerfstudio's COLMAP parser uses image.png. Both names
    refer to the same mask bytes. Input images remain intact.
    """
    from PIL import Image, ImageDraw
    import torch  # type: ignore[import-not-found]
    from torchvision.models.detection import (  # type: ignore[import-not-found]
        fasterrcnn_mobilenet_v3_large_320_fpn,
    )
    from torchvision.transforms.functional import pil_to_tensor  # type: ignore[import-not-found]

    # Validate policy and staged model before creating the output tree.
    padded_person_boxes(
        {"boxes": [], "labels": [], "scores": []},
        width=1,
        height=1,
        score_threshold=score_threshold,
        padding_fraction=padding_fraction,
    )
    if threads < 1 or not weights.is_file() or sha256_file(weights) != weights_sha256:
        raise ValueError("person-mask weights or thread count differ from the request")
    paths = sorted(
        path for path in images.rglob("*") if path.suffix.lower() in {".jpg", ".jpeg"}
    )
    if not paths:
        raise ValueError("person masking requires prepared JPEG images")
    if len({path.relative_to(images).with_suffix(".png") for path in paths}) != len(paths):
        raise ValueError("person-mask training filenames collide")
    output.mkdir(parents=True, exist_ok=False)
    torch.set_num_threads(threads)
    model = fasterrcnn_mobilenet_v3_large_320_fpn(weights=None, weights_backbone=None).eval()
    model.load_state_dict(torch.load(weights, map_location="cpu", weights_only=True))
    records = []
    with torch.inference_mode():
        for ordinal, path in enumerate(paths, 1):
            with Image.open(path) as source:
                image = source.convert("RGB")
            prediction = model([pil_to_tensor(image).float() / 255])[0]
            boxes = padded_person_boxes(
                prediction,
                width=image.width,
                height=image.height,
                score_threshold=score_threshold,
                padding_fraction=padding_fraction,
            )
            mask = Image.new("L", image.size, 255)
            draw = ImageDraw.Draw(mask)
            for left, top, right, bottom in boxes:
                draw.rectangle((left, top, right - 1, bottom - 1), fill=0)
            relative = path.relative_to(images)
            destination = output / (str(relative) + ".png")
            destination.parent.mkdir(parents=True, exist_ok=True)
            mask.save(destination)
            (output / relative.with_suffix(".png")).hardlink_to(destination)
            records.append(
                {
                    "image": relative.as_posix(),
                    "image_sha256": sha256_file(path),
                    "mask_sha256": sha256_file(destination),
                    "person_boxes": boxes,
                    "masked_fraction": mask.histogram()[0] / (image.width * image.height),
                }
            )
            if ordinal % 50 == 0:
                print(f"Masked {ordinal}/{len(paths)} views", flush=True)
    result = {
        "schema_version": 1,
        "model": "fasterrcnn_mobilenet_v3_large_320_fpn_COCO_V1",
        "weights_sha256": weights_sha256,
        "score_threshold": score_threshold,
        "padding_fraction": padding_fraction,
        "static_pixel_value": 255,
        "images": records,
    }
    (output / "masks.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def main() -> None:
    """Mask a prepared perspective dataset using an explicitly pinned local model."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--images", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--weights-sha256", required=True)
    parser.add_argument("--score-threshold", type=float, default=0.7)
    parser.add_argument("--padding-fraction", type=float, default=0.1)
    parser.add_argument("--threads", type=int, default=4)
    prepare_person_masks(**vars(parser.parse_args()))


if __name__ == "__main__":
    main()
