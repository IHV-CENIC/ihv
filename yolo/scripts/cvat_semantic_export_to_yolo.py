"""Convert accepted CVAT image exports to YOLO semantic trial inputs.

The caller verifies the CVAT jobs are accepted before exporting. This converter
keeps uncovered pixels ignored and records how overlapping masks were resolved.
A versioned CVAT label profile in ``yolo/config`` sets the class IDs.
``cvat_image_export`` reads and checks the export.
"""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image
import yaml

from yolo.scripts.cvat_image_export import (
    CvatImageExport,
    decode_mask,
    load_label_profile,
    staged_dataset,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LABEL_PROFILE = REPO_ROOT / "yolo/config/vineyard-semantic-v2.cvat-labels.json"
IGNORED_PIXEL = 255


def semantic_map(
    image: ET.Element, labels: tuple[str, ...]
) -> tuple[np.ndarray, dict[str, int]]:
    """Make an exclusive class map. Smaller CVAT regions win overlaps."""
    width, height = int(image.get("width", "0")), int(image.get("height", "0"))
    if width <= 0 or height <= 0:
        raise ValueError("CVAT image dimensions are missing")
    class_map = np.full((height, width), IGNORED_PIXEL, dtype=np.uint8)
    regions = []
    for shape in image:
        label = shape.get("label")
        if shape.tag != "mask" or label not in labels:
            raise ValueError(f"unsupported CVAT semantic shape: {shape.tag} {label}")
        mask, left, top = decode_mask(shape, (width, height))
        area = int(mask.sum())
        regions.append((area, labels.index(label), mask, left, top))
    if not regions:
        raise ValueError("CVAT image has no semantic masks")
    overlaps = 0
    for _, class_id, mask, left, top in sorted(regions, key=lambda item: (-item[0], item[1])):
        region = class_map[top : top + mask.shape[0], left : left + mask.shape[1]]
        overlaps += int(
            np.count_nonzero(mask & (region != IGNORED_PIXEL) & (region != class_id))
        )
        region[mask] = class_id
    return class_map, {
        "regions": len(regions),
        "overlap_pixels": overlaps,
        "ignored_pixels": int(np.count_nonzero(class_map == IGNORED_PIXEL)),
    }


def convert_export(
    export: Path, dataset: Path, split: str, labels: tuple[str, ...]
) -> dict[str, object]:
    """Convert one task ZIP, retaining its digest and image-level counts."""
    if split not in {"train", "val"}:
        raise ValueError("split must be train or val")
    counts: Counter[str] = Counter()
    with CvatImageExport(export, labels) as accepted:
        for image in accepted.images():
            mask, stats = semantic_map(image.element, labels)
            image_path = dataset / "images" / split / f"{image.stem}.png"
            mask_path = dataset / "masks" / split / f"{image.stem}.png"
            image_path.parent.mkdir(parents=True, exist_ok=True)
            mask_path.parent.mkdir(parents=True, exist_ok=True)
            image_path.write_bytes(image.data)
            Image.fromarray(mask).save(mask_path)
            counts.update(stats)
            counts["images"] += 1
    return {
        "task_id": accepted.task_id,
        "split": split,
        "export_sha256": accepted.sha256,
        "counts": dict(counts),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train-export", type=Path, required=True)
    parser.add_argument("--val-export", type=Path, required=True)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--labels", type=Path, default=DEFAULT_LABEL_PROFILE)
    args = parser.parse_args()
    labels = load_label_profile(args.labels)
    if len(labels) >= IGNORED_PIXEL:
        raise ValueError(f"label profile {args.labels} has too many labels for 8-bit masks")
    with staged_dataset(args.dataset) as staging:
        summaries = [
            convert_export(args.train_export, staging, "train", labels),
            convert_export(args.val_export, staging, "val", labels),
        ]
        configuration = {
            "path": str(args.dataset.resolve()),
            "train": "images/train",
            "val": "images/val",
            "masks_dir": "masks",
            "names": dict(enumerate(labels)),
        }
        (staging / "data.yaml").write_text(yaml.safe_dump(configuration, sort_keys=False))
        (staging / "manifest.json").write_text(
            json.dumps(
                {
                    "kind": "cvat_accepted_semantic_trial",
                    "labels": labels,
                    "label_profile": {
                        "path": str(args.labels),
                        "sha256": hashlib.sha256(args.labels.read_bytes()).hexdigest(),
                    },
                    "overlap_policy": "larger regions first; smaller regions override",
                    "uncovered_pixel": IGNORED_PIXEL,
                    "exports": summaries,
                },
                indent=2,
            )
            + "\n"
        )
    print(json.dumps(summaries, indent=2))


if __name__ == "__main__":
    main()
