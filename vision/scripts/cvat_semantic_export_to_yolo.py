"""Convert accepted CVAT image exports to YOLO semantic trial inputs.

The caller verifies the CVAT jobs are accepted before exporting. This converter
keeps uncovered pixels ignored and records how overlapping masks were resolved.
A versioned CVAT label profile in ``vision/config`` sets the class IDs.
``cvat_image_export`` reads and checks the export.
"""

from __future__ import annotations

from collections.abc import Mapping
import io
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image

from vision.scripts.cvat_image_export import (
    TrialFormat,
    convert_trial_export,
    decode_mask,
    load_label_profile,
    parse_trial_arguments,
    write_trial_dataset,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LABEL_PROFILE = REPO_ROOT / "vision/config/vineyard-semantic-v2.cvat-labels.json"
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


def _mask_file(image: ET.Element, labels: tuple[str, ...]) -> tuple[bytes, Mapping[str, int]]:
    """Return one image's class-map PNG and its region counts."""
    mask, stats = semantic_map(image, labels)
    png = io.BytesIO()
    Image.fromarray(mask).save(png, format="PNG")
    return png.getvalue(), stats


SEMANTIC_TRIAL = TrialFormat(
    kind="cvat_accepted_semantic_trial",
    target_dir="masks",
    target_suffix=".png",
    encode=_mask_file,
    data_config={"masks_dir": "masks"},
    policy={
        "overlap_policy": "larger regions first; smaller regions override",
        "uncovered_pixel": IGNORED_PIXEL,
    },
)


def convert_export(
    export: Path, dataset: Path, split: str, labels: tuple[str, ...]
) -> dict[str, object]:
    """Convert one task ZIP, retaining its digest and image-level counts."""
    return convert_trial_export(export, dataset, split, labels, SEMANTIC_TRIAL)


def main() -> None:
    args = parse_trial_arguments(__doc__, default_labels=DEFAULT_LABEL_PROFILE)
    labels = load_label_profile(args.labels)
    if len(labels) >= IGNORED_PIXEL:
        raise ValueError(f"label profile {args.labels} has too many labels for 8-bit masks")
    print(json.dumps(write_trial_dataset(args, labels, SEMANTIC_TRIAL), indent=2))


if __name__ == "__main__":
    main()
