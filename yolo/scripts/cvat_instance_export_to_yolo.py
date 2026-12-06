"""Convert accepted CVAT instance masks to YOLO segmentation trial inputs.

Each CVAT mask is one instance. A YOLO segmentation label holds one polygon for each
instance. A mask with separate parts fails the conversion, and the error names its image. The
outer outline fills any hole inside a mask, and the counts record each filled hole. The caller
verifies that every CVAT job is accepted. A versioned CVAT label profile in ``yolo/config``
sets the class IDs. ``cvat_image_export`` reads and checks the export.
"""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import cv2
import numpy as np
import yaml

from yolo.scripts.cvat_image_export import (
    CvatImageExport,
    decode_mask,
    load_label_profile,
    staged_dataset,
)


def instance_polygons(
    image: ET.Element, labels: tuple[str, ...]
) -> tuple[list[str], dict[str, int]]:
    """Return one YOLO segmentation line for each CVAT mask in one image.

    Args:
        image: CVAT ``image`` element with its mask shapes.
        labels: Label profile. Each name's position is its class ID.

    Returns:
        The label lines in mask order, and the instance and filled-hole counts.

    Raises:
        ValueError: If the image has no dimensions, a shape is not a profile mask, or a mask
            has no pixels, has separate parts, or is too small for a polygon.
    """
    name = image.get("name", "")
    width, height = int(image.get("width", "0")), int(image.get("height", "0"))
    if width <= 0 or height <= 0:
        raise ValueError(f"CVAT image {name} has no dimensions")
    lines = []
    counts: Counter[str] = Counter(instances=0, filled_holes=0)
    for index, shape in enumerate(image):
        label = shape.get("label")
        if shape.tag != "mask" or label not in labels:
            raise ValueError(f"unsupported CVAT instance shape in {name}: {shape.tag} {label}")
        mask, left, top = decode_mask(shape, (width, height))
        if not mask.any():
            raise ValueError(f"CVAT mask {index} ({label}) in {name} has no pixels")
        contours, hierarchy = cv2.findContours(
            mask.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE
        )
        outlines = [
            contour for contour, (_, _, _, parent) in zip(contours, hierarchy[0]) if parent < 0
        ]
        if len(outlines) != 1:
            raise ValueError(
                f"CVAT mask {index} ({label}) in {name} has {len(outlines)} separate parts"
            )
        points = outlines[0].reshape(-1, 2)
        if len(points) < 3:
            raise ValueError(
                f"CVAT mask {index} ({label}) in {name} is too small for a polygon"
            )
        coordinates = " ".join(
            f"{(left + x) / width:.6g} {(top + y) / height:.6g}" for x, y in points
        )
        lines.append(f"{labels.index(label)} {coordinates}")
        counts["instances"] += 1
        counts["filled_holes"] += len(contours) - len(outlines)
    return lines, dict(counts)


def convert_export(
    export: Path, dataset: Path, split: str, labels: tuple[str, ...]
) -> dict[str, object]:
    """Write the images and YOLO label files of one task ZIP.

    Args:
        export: Accepted CVAT for images 1.1 export ZIP.
        dataset: Dataset root. The images go in ``images/<split>`` and the labels in
            ``labels/<split>``.
        split: ``train`` or ``val``.
        labels: Label profile. Each name's position is its class ID.

    Returns:
        The task ID, the split, the export SHA-256, and the image and instance counts.

    Raises:
        ValueError: If the split is unknown, or the export or a mask fails a check.
    """
    if split not in {"train", "val"}:
        raise ValueError("split must be train or val")
    counts: Counter[str] = Counter(images=0, instances=0, filled_holes=0, empty_images=0)
    with CvatImageExport(export, labels) as accepted:
        for image in accepted.images():
            lines, stats = instance_polygons(image.element, labels)
            image_path = dataset / "images" / split / f"{image.stem}.png"
            label_path = dataset / "labels" / split / f"{image.stem}.txt"
            image_path.parent.mkdir(parents=True, exist_ok=True)
            label_path.parent.mkdir(parents=True, exist_ok=True)
            image_path.write_bytes(image.data)
            label_path.write_text("".join(f"{line}\n" for line in lines))
            counts.update(stats)
            counts["images"] += 1
            if not lines:
                counts["empty_images"] += 1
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
    parser.add_argument("--labels", type=Path, required=True)
    args = parser.parse_args()
    labels = load_label_profile(args.labels)
    with staged_dataset(args.dataset) as staging:
        summaries = [
            convert_export(args.train_export, staging, "train", labels),
            convert_export(args.val_export, staging, "val", labels),
        ]
        configuration = {
            "path": str(args.dataset.resolve()),
            "train": "images/train",
            "val": "images/val",
            "names": dict(enumerate(labels)),
        }
        (staging / "data.yaml").write_text(yaml.safe_dump(configuration, sort_keys=False))
        (staging / "manifest.json").write_text(
            json.dumps(
                {
                    "kind": "cvat_accepted_instance_trial",
                    "labels": labels,
                    "label_profile": {
                        "path": str(args.labels),
                        "sha256": hashlib.sha256(args.labels.read_bytes()).hexdigest(),
                    },
                    "instance_rule": "One CVAT mask is one instance. A mask with separate "
                    "parts fails. The outer outline fills holes.",
                    "exports": summaries,
                },
                indent=2,
            )
            + "\n"
        )
    print(json.dumps(summaries, indent=2))


if __name__ == "__main__":
    main()
