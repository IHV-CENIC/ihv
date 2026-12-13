"""Convert accepted CVAT instance masks to YOLO segmentation trial inputs.

Each CVAT mask is one instance. A YOLO segmentation label holds one polygon for each
instance. A mask with separate parts fails the conversion, and the error names its image. The
outer outline fills any hole inside a mask, and the counts record each filled hole. The caller
verifies that every CVAT job is accepted. A versioned CVAT label profile in ``vision/config``
sets the class IDs. ``cvat_image_export`` reads and checks the export.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import cv2
import numpy as np

from vision.scripts.cvat_image_export import (
    TrialFormat,
    convert_trial_export,
    decode_mask,
    load_label_profile,
    parse_trial_arguments,
    write_trial_dataset,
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


def _label_file(image: ET.Element, labels: tuple[str, ...]) -> tuple[bytes, Mapping[str, int]]:
    """Return one image's YOLO label file and its instance counts."""
    lines, stats = instance_polygons(image, labels)
    text = "".join(f"{line}\n" for line in lines)
    return text.encode(), {**stats, "empty_images": int(not lines)}


INSTANCE_TRIAL = TrialFormat(
    kind="cvat_accepted_instance_trial",
    target_dir="labels",
    target_suffix=".txt",
    encode=_label_file,
    count_keys=("images", "instances", "filled_holes", "empty_images"),
    policy={
        "instance_rule": "One CVAT mask is one instance. A mask with separate "
        "parts fails. The outer outline fills holes.",
    },
)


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
    return convert_trial_export(export, dataset, split, labels, INSTANCE_TRIAL)


def main() -> None:
    args = parse_trial_arguments(__doc__)
    summaries = write_trial_dataset(args, load_label_profile(args.labels), INSTANCE_TRIAL)
    print(json.dumps(summaries, indent=2))


if __name__ == "__main__":
    main()
