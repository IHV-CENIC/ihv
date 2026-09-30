"""Probe revised vineyard concepts on sampled I360 frames before video propagation."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import boto3
import cv2
import numpy as np
from PIL import Image
import torch  # type: ignore[import-not-found]

from sam3.model.sam3_image_processor import Sam3Processor  # type: ignore[import-not-found]
from sam3.model_builder import build_sam3_image_model  # type: ignore[import-not-found]


BUCKET = "ihv-cenic"
SOURCE_PREFIX = "_cvat/semantic/i360-p-20260724-161356-001"
OUTPUT_PREFIX = os.environ.get(
    "PILOT_OUTPUT_PREFIX", "_cvat/semantic/i360-p-20260724-161356-001-v2/pilot"
)
FRAMES = tuple(int(item) for item in os.environ.get("PILOT_FRAMES", "2,45,90").split(","))
PROMPTS = json.loads(Path("/scripts/prompts.json").read_text())
WORK = Path("/work/pilot")
WORK.mkdir(parents=True, exist_ok=True)
S3 = boto3.client("s3", endpoint_url=os.environ["S3_ENDPOINT_URL"])


def union_masks(value: torch.Tensor, height: int, width: int) -> tuple[np.ndarray, int]:
    """Combine the instances returned for one concept into a binary scene mask."""
    masks = value.detach().cpu().numpy()
    if masks.size == 0:
        return np.zeros((height, width), dtype=bool), 0
    if masks.ndim == 4 and masks.shape[1] == 1:
        masks = masks[:, 0]
    if masks.ndim != 3 or masks.shape[1:] != (height, width):
        raise ValueError(f"unexpected masks: {masks.shape}")
    return np.any(masks, axis=0), masks.shape[0]


def contact_sheet(frame: np.ndarray, masks: dict[str, np.ndarray]) -> np.ndarray:
    """Show the original frame and each concept mask at a readable review size."""
    size = 512
    cols = 4
    tiles = []
    palette = (
        (30, 220, 30),
        (240, 150, 30),
        (30, 170, 250),
        (190, 40, 230),
        (50, 50, 240),
        (230, 230, 50),
        (100, 180, 80),
        (200, 90, 90),
        (210, 180, 30),
    )
    source = cv2.resize(frame, (size, size), interpolation=cv2.INTER_AREA)
    tiles.append(source)
    if len(masks) > len(palette):
        raise ValueError("contact sheet has more concepts than colors")
    for (label, mask), color in zip(masks.items(), palette):
        tile = source.copy()
        small_mask = cv2.resize(
            mask.astype(np.uint8), (size, size), interpolation=cv2.INTER_NEAREST
        )
        tile[small_mask > 0] = (
            tile[small_mask > 0].astype(np.float32) * 0.45 + np.asarray(color) * 0.55
        ).astype(np.uint8)
        tiles.append(tile)
    while len(tiles) % cols:
        tiles.append(np.zeros_like(source))
    rows = []
    labels = ["source", *masks]
    for start in range(0, len(tiles), cols):
        cells = []
        for offset, tile in enumerate(tiles[start : start + cols]):
            index = start + offset
            if index < len(labels):
                cv2.rectangle(tile, (0, 0), (size, 42), (0, 0, 0), -1)
                cv2.putText(
                    tile,
                    labels[index],
                    (12, 30),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8,
                    (255, 255, 255),
                    2,
                )
            cells.append(tile)
        rows.append(np.concatenate(cells, axis=1))
    return np.concatenate(rows, axis=0)


def main() -> None:
    """Run the pinned SAM3 image model on early, middle, and late review frames."""
    if not torch.cuda.is_available():
        raise RuntimeError("SAM3 pilot needs CUDA")
    model = build_sam3_image_model(checkpoint_path="/work/sam3.pt", load_from_HF=False)
    processor = Sam3Processor(model)
    for stream in (0, 1):
        for number in FRAMES:
            filename = f"raw-fisheye-{number:06d}.png"
            source_key = f"{SOURCE_PREFIX}/review/stream{stream}/frames/{filename}"
            local = WORK / filename
            S3.download_file(BUCKET, source_key, str(local))
            digest = hashlib.sha256(local.read_bytes()).hexdigest()
            frame = cv2.imread(str(local), cv2.IMREAD_COLOR)
            if frame is None or frame.shape[:2] != (1536, 1536):
                raise ValueError((source_key, None if frame is None else frame.shape))
            masks = {}
            metrics = {}
            with torch.autocast(device_type="cuda", dtype=torch.bfloat16):
                state = processor.set_image(Image.open(local).convert("RGB"))
                for label, prompt in PROMPTS.items():
                    processor.reset_all_prompts(state)
                    output = processor.set_text_prompt(prompt=prompt, state=state)
                    mask, instances = union_masks(output["masks"], 1536, 1536)
                    masks[label] = mask
                    scores = output["scores"].detach().cpu().tolist()
                    metrics[label] = {
                        "prompt": prompt,
                        "instances": instances,
                        "pixels": int(mask.sum()),
                        "coverage": round(float(mask.mean()), 6),
                        "scores": [round(float(score), 4) for score in scores],
                    }
                    print(stream, number, label, metrics[label], flush=True)
            sheet = contact_sheet(frame, masks)
            preview = WORK / f"stream{stream}-{number:06d}-contact.jpg"
            if not cv2.imwrite(str(preview), sheet, [cv2.IMWRITE_JPEG_QUALITY, 90]):
                raise RuntimeError(preview)
            base = f"{OUTPUT_PREFIX}/stream{stream}/frame-{number:06d}"
            S3.upload_file(
                str(preview),
                BUCKET,
                f"{base}-contact.jpg",
                ExtraArgs={"ContentType": "image/jpeg"},
            )
            summary = {
                "status": "complete",
                "review_status": "unreviewed_candidate",
                "stream": stream,
                "review_image_number": number,
                "source_key": source_key,
                "source_sha256": digest,
                "model_commit": "2345a4ad109ac29c569da749c91d84f10dc08c40",
                "checkpoint": "_cvat/models/sam3/sam3.pt",
                "concepts": metrics,
                "contact_key": f"{base}-contact.jpg",
            }
            S3.put_object(
                Bucket=BUCKET,
                Key=f"{base}.json",
                Body=(json.dumps(summary, indent=2, sort_keys=True) + "\n").encode(),
                ContentType="application/json",
            )
            local.unlink()
    print("PILOT COMPLETE", flush=True)


if __name__ == "__main__":
    main()
