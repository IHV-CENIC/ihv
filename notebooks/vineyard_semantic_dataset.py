"""Validate the grouped PNG-mask contract for vineyard semantic segmentation."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import yaml


VINEYARD_SEMANTIC_NAMES = {
    0: "background",
    1: "canopy",
    2: "ground_soil",
    3: "sky_road",
    4: "trellis_row",
}
REQUIRED_METADATA_FIELDS = (
    "image",
    "mask",
    "split",
    "block_id",
    "capture_date",
    "lighting",
    "growth_stage",
    "camera_view",
    "projection",
    "review_state",
    "uncertainty",
)
VALID_PROJECTIONS = {"rectilinear_camera", "rectilinear_crop", "rectilinear_tile"}
VALID_SPLITS = {"train", "val", "test"}


@dataclass(frozen=True)
class SemanticDataset:
    """Resolved paths from a valid vineyard semantic dataset YAML file."""

    root: Path
    train: str
    val: str
    masks_dir: str


@dataclass(frozen=True)
class ManifestSummary:
    """The group-aware review metadata accepted for a training run."""

    samples: int
    groups: int
    splits: tuple[str, ...]


def _normalized_names(names: Any) -> dict[int, str]:
    """Normalize YAML's numeric or string class keys for a strict comparison."""
    if not isinstance(names, dict):
        raise ValueError("dataset names must be a class-id mapping")
    try:
        return {int(key): str(value) for key, value in names.items()}
    except (TypeError, ValueError) as error:
        raise ValueError("dataset names must use integer class ids") from error


def validate_dataset_config(dataset_yaml: Path) -> SemanticDataset:
    """Validate the fixed class map and PNG-mask layout used for vineyard labels."""
    payload = yaml.safe_load(dataset_yaml.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"dataset YAML must be a mapping: {dataset_yaml}")

    required = ("path", "train", "val", "masks_dir", "names")
    missing = [key for key in required if not payload.get(key)]
    if missing:
        raise ValueError(f"dataset YAML is missing required keys: {', '.join(missing)}")
    if payload["masks_dir"] != "masks":
        raise ValueError("vineyard semantic masks_dir must be 'masks'")
    if _normalized_names(payload["names"]) != VINEYARD_SEMANTIC_NAMES:
        raise ValueError(
            "vineyard semantic class map must be "
            f"{VINEYARD_SEMANTIC_NAMES!r}"
        )

    root = Path(payload["path"])
    if not root.is_absolute():
        root = dataset_yaml.parent / root
    return SemanticDataset(
        root=root,
        train=str(payload["train"]),
        val=str(payload["val"]),
        masks_dir=str(payload["masks_dir"]),
    )


def _read_manifest(manifest_path: Path) -> list[dict[str, Any]]:
    """Read non-empty JSONL records and reject malformed review metadata."""
    records: list[dict[str, Any]] = []
    lines = manifest_path.read_text(encoding="utf-8").splitlines()
    for line_number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as error:
            raise ValueError(f"invalid JSON at {manifest_path}:{line_number}") from error
        if not isinstance(record, dict):
            raise ValueError(f"manifest record {line_number} must be an object")
        records.append(record)
    if not records:
        raise ValueError(f"review manifest contains no samples: {manifest_path}")
    return records


def _validate_record(
    dataset: SemanticDataset, record: dict[str, Any], check_files: bool
) -> tuple[str, str]:
    """Validate one manifest row and return its block/date holdout group."""
    missing = [field for field in REQUIRED_METADATA_FIELDS if not record.get(field)]
    if missing:
        raise ValueError(f"semantic review record is missing: {', '.join(missing)}")
    split = str(record["split"])
    if split not in VALID_SPLITS:
        raise ValueError(f"unsupported dataset split: {split}")
    if str(record["projection"]) not in VALID_PROJECTIONS:
        raise ValueError(
            "projection must be a rectilinear camera, crop, or tile representation"
        )
    try:
        date.fromisoformat(str(record["capture_date"]))
    except ValueError as error:
        raise ValueError("capture_date must use YYYY-MM-DD") from error

    image = Path(str(record["image"]))
    mask = Path(str(record["mask"]))
    expected_image = Path("images") / split
    expected_mask = Path(dataset.masks_dir) / split
    if image.parts[:2] != expected_image.parts:
        raise ValueError(f"image must be under {expected_image}: {image}")
    if mask.parts[:2] != expected_mask.parts:
        raise ValueError(f"mask must be under {expected_mask}: {mask}")
    if image.stem != mask.stem or mask.suffix.lower() not in {".png", ".tif", ".tiff"}:
        raise ValueError("each lossless mask must match its image stem")
    missing_files = not (dataset.root / image).is_file() or not (dataset.root / mask).is_file()
    if check_files and missing_files:
        raise ValueError(f"missing image or mask for semantic review record: {image}")
    return str(record["block_id"]), str(record["capture_date"])


def validate_review_manifest(
    dataset: SemanticDataset, manifest_path: Path, *, check_files: bool = True
) -> ManifestSummary:
    """Require block/date-disjoint splits and rectilinear review metadata."""
    group_splits: dict[tuple[str, str], str] = {}
    seen_splits: set[str] = set()
    records = _read_manifest(manifest_path)
    for record in records:
        group = _validate_record(dataset, record, check_files)
        split = str(record["split"])
        previous = group_splits.setdefault(group, split)
        if previous != split:
            raise ValueError(
                f"block/date group {group!r} leaks across {previous!r} and {split!r}"
            )
        seen_splits.add(split)
    if "train" not in seen_splits or "val" not in seen_splits:
        raise ValueError("review manifest must contain both train and val groups")
    return ManifestSummary(len(records), len(group_splits), tuple(sorted(seen_splits)))


def main() -> None:
    """Run the same validation outside Jupyter before an expensive GPU training job."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset_yaml", type=Path)
    parser.add_argument("review_manifest", type=Path)
    parser.add_argument("--skip-file-check", action="store_true")
    args = parser.parse_args()

    dataset = validate_dataset_config(args.dataset_yaml)
    summary = validate_review_manifest(
        dataset, args.review_manifest, check_files=not args.skip_file_check
    )
    print(
        f"validated {summary.samples} samples in {summary.groups} block/date groups "
        f"across {', '.join(summary.splits)}"
    )


if __name__ == "__main__":
    main()
