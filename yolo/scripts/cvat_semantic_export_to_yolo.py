"""Convert accepted CVAT image exports to YOLO semantic trial inputs.

The caller verifies the CVAT jobs are accepted before exporting. This converter
keeps uncovered pixels ignored and records how overlapping masks were resolved.
"""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import io
import json
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
from PIL import Image
import yaml

from yolo.yolo26_shim.cvat import SEMANTIC_LABELS


def decode_mask(shape: ET.Element, image_size: tuple[int, int]) -> tuple[np.ndarray, int, int]:
    """Decode one CVAT XML mask to its bounded binary array."""
    width, height = image_size
    left, top = int(shape.get("left", "-1")), int(shape.get("top", "-1"))
    mask_width, mask_height = int(shape.get("width", "0")), int(shape.get("height", "0"))
    if (
        left < 0
        or top < 0
        or mask_width <= 0
        or mask_height <= 0
        or left + mask_width > width
        or top + mask_height > height
    ):
        raise ValueError("CVAT mask bounds exceed the source image")
    counts = np.fromstring(shape.get("rle", ""), dtype=np.int64, sep=",")
    if np.any(counts < 0) or int(counts.sum()) != mask_width * mask_height:
        raise ValueError("CVAT mask RLE does not cover its bounding box")
    pixels = np.repeat(np.arange(len(counts)) % 2, counts).astype(bool)
    return pixels.reshape(mask_height, mask_width), left, top


def semantic_map(image: ET.Element) -> tuple[np.ndarray, dict[str, int]]:
    """Make an exclusive class map; smaller CVAT regions win overlaps."""
    width, height = int(image.get("width", "0")), int(image.get("height", "0"))
    if width <= 0 or height <= 0:
        raise ValueError("CVAT image dimensions are missing")
    class_map = np.full((height, width), 255, dtype=np.uint8)
    regions = []
    for shape in image:
        label = shape.get("label")
        if shape.tag != "mask" or label not in SEMANTIC_LABELS:
            raise ValueError(f"unsupported CVAT semantic shape: {shape.tag} {label}")
        mask, left, top = decode_mask(shape, (width, height))
        area = int(mask.sum())
        regions.append((area, SEMANTIC_LABELS.index(label), mask, left, top))
    if not regions:
        raise ValueError("CVAT image has no semantic masks")
    overlaps = 0
    for _, class_id, mask, left, top in sorted(regions, key=lambda item: (-item[0], item[1])):
        region = class_map[top : top + mask.shape[0], left : left + mask.shape[1]]
        overlaps += int(np.count_nonzero(mask & (region != 255) & (region != class_id)))
        region[mask] = class_id
    return class_map, {
        "regions": len(regions),
        "overlap_pixels": overlaps,
        "ignored_pixels": int(np.count_nonzero(class_map == 255)),
    }


def convert_export(export: Path, dataset: Path, split: str) -> dict[str, object]:
    """Convert one task ZIP, retaining its digest and image-level counts."""
    if split not in {"train", "val"}:
        raise ValueError("split must be train or val")
    with zipfile.ZipFile(export) as archive:
        root = ET.fromstring(archive.read("annotations.xml"))
        task = root.find("meta/task")
        task_id_text = task.findtext("id") if task is not None else None
        if task is None or task_id_text is None:
            raise ValueError("CVAT task identity is missing")
        task_id = int(task_id_text)
        labels = tuple(label.findtext("name") for label in task.findall("labels/label"))
        if labels != SEMANTIC_LABELS:
            raise ValueError("CVAT export labels do not match the YOLO semantic contract")
        images = root.findall("image")
        if len(images) != int(task.findtext("size", "-1")):
            raise ValueError("CVAT export image count does not match task size")
        counts: Counter[str] = Counter()
        for image in images:
            source_name = image.get("name", "")
            if source_name.startswith("/") or ".." in Path(source_name).parts:
                raise ValueError("unsafe CVAT image path")
            raw = archive.read("images/" + source_name)
            with Image.open(io.BytesIO(raw)) as check:
                if check.size != (int(image.get("width", "0")), int(image.get("height", "0"))):
                    raise ValueError("CVAT image dimensions differ from annotations")
                check.verify()
            mask, stats = semantic_map(image)
            stem = f"task{task_id}-frame{int(image.get('id', '-1')):06d}"
            image_path = dataset / "images" / split / f"{stem}.png"
            mask_path = dataset / "masks" / split / f"{stem}.png"
            image_path.parent.mkdir(parents=True, exist_ok=True)
            mask_path.parent.mkdir(parents=True, exist_ok=True)
            image_path.write_bytes(raw)
            Image.fromarray(mask).save(mask_path)
            counts.update(stats)
            counts["images"] += 1
        digest = hashlib.sha256(export.read_bytes()).hexdigest()
        return {
            "task_id": task_id,
            "split": split,
            "export_sha256": digest,
            "counts": dict(counts),
        }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train-export", type=Path, required=True)
    parser.add_argument("--val-export", type=Path, required=True)
    parser.add_argument("--dataset", type=Path, required=True)
    args = parser.parse_args()
    if args.dataset.exists() and any(args.dataset.iterdir()):
        raise SystemExit("dataset directory must be empty")
    args.dataset.mkdir(parents=True, exist_ok=True)
    summaries = [
        convert_export(args.train_export, args.dataset, "train"),
        convert_export(args.val_export, args.dataset, "val"),
    ]
    configuration = {
        "path": str(args.dataset.resolve()),
        "train": "images/train",
        "val": "images/val",
        "masks_dir": "masks",
        "names": dict(enumerate(SEMANTIC_LABELS)),
    }
    (args.dataset / "data.yaml").write_text(yaml.safe_dump(configuration, sort_keys=False))
    (args.dataset / "manifest.json").write_text(
        json.dumps(
            {
                "kind": "cvat_accepted_semantic_trial",
                "labels": SEMANTIC_LABELS,
                "overlap_policy": "larger regions first; smaller regions override",
                "uncovered_pixel": 255,
                "exports": summaries,
            },
            indent=2,
        )
        + "\n"
    )
    print(json.dumps(summaries, indent=2))


if __name__ == "__main__":
    main()
