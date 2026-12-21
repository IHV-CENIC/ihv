"""Write and check the receipt that binds a Splat training overlay to its scene.

A training overlay is a folder with one file per scene view, such as a depth prior or a sky
mask, that a trainer adds to the cached training rows. Its ``ready.json`` receipt binds the
folder to one scene manifest by SHA-256, and binds each file to its view by SHA-256. A prepare
step writes the receipt with ``write_receipt``, and the trainer checks it with
``read_overlay``. Both sides use the same ``OverlayKind``, so the status, the file key and the
checks cannot drift apart. A new overlay adds one kind here.

The trainer runtime image, the COLMAP runner image, and the ``/tmp/tool`` layout of the DA3
depth Job copy this file, so it uses only the standard library and ``common.io.file_hashes``.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

from common.io.file_hashes import sha256_file

RECEIPT = "ready.json"


@dataclass(frozen=True)
class OverlayKind:
    """One kind of training overlay.

    ``status`` marks a complete receipt, ``key`` names the file of each frame record, and
    ``name`` is the singular noun that the errors use.
    """

    status: str
    key: str
    name: str


DEPTH_PRIOR = OverlayKind("depth_prior_prepared", "depth", "depth prior")
SKY_MASK = OverlayKind("sky_loss_masks_prepared", "sky", "sky mask")


def _splits(manifest: Path) -> dict[str, str]:
    """Return the split of each view in a scene manifest."""
    return {
        frame["image"]: frame["split"] for frame in json.loads(manifest.read_text())["frames"]
    }


def _check_coverage(
    kind: OverlayKind, images: Iterable[str], splits: Mapping[str, str]
) -> None:
    """Raise ValueError unless the images are exactly the training views of the manifest."""
    if set(images) != {image for image, split in splits.items() if split == "train"}:
        raise ValueError(f"the {kind.name}s do not cover the training views")


def write_receipt(
    overlay: Path,
    manifest: Path,
    kind: OverlayKind,
    frames: Iterable[Mapping[str, Any]],
    **facts: Any,
) -> dict[str, Any]:
    """Write the receipt of an overlay whose files exist, and return it.

    Each frame gives ``image`` and, under ``kind.key``, the path of its file in ``overlay``.
    Other frame fields, such as depth statistics, stay in the record. The receipt adds the
    split of each view from the manifest and the SHA-256 of each file. ``facts``, such as the
    model, go to the top of the receipt. Raise ValueError, and write nothing, for a receipt
    that ``read_overlay`` would not accept.
    """
    owned_facts = {"status", "manifest_sha256", "frames"} & facts.keys()
    if owned_facts:
        raise ValueError(f"the receipt owns these fields: {sorted(owned_facts)}")
    splits = _splits(manifest)
    records = []
    for frame in frames:
        image, path = frame["image"], Path(frame[kind.key])
        extra = {
            field: value for field, value in frame.items() if field not in ("image", kind.key)
        }
        owned_fields = {"split", "sha256"} & extra.keys()
        if owned_fields:
            raise ValueError(f"the receipt owns these frame fields: {sorted(owned_fields)}")
        if image not in splits:
            raise ValueError(f"a {kind.name} view is not in the scene manifest: {image}")
        if not path.is_relative_to(overlay):
            raise ValueError(f"a {kind.name} file is outside the overlay: {path}")
        records.append(
            {
                "image": image,
                "split": splits[image],
                kind.key: path.relative_to(overlay).as_posix(),
                "sha256": sha256_file(path),
                **extra,
            }
        )
    _check_coverage(kind, (row["image"] for row in records if row["split"] == "train"), splits)
    receipt = {
        "status": kind.status,
        **facts,
        "manifest_sha256": sha256_file(manifest),
        "frames": records,
    }
    (overlay / RECEIPT).write_text(json.dumps(receipt, indent=2) + "\n")
    return receipt


def read_overlay(overlay: Path, manifest: Path, kind: OverlayKind) -> dict[str, Path]:
    """Return the file of each training view, checked against the overlay receipt.

    Raise ValueError when the receipt is not complete for this kind, belongs to another
    manifest, misses a training view, or records a file that has changed.
    """
    receipt = json.loads((overlay / RECEIPT).read_text())
    if receipt.get("status") != kind.status:
        raise ValueError(f"the {kind.name} overlay is not prepared")
    if receipt.get("manifest_sha256") != sha256_file(manifest):
        raise ValueError(f"the {kind.name}s belong to another scene manifest")
    records = {row["image"]: row for row in receipt["frames"] if row["split"] == "train"}
    _check_coverage(kind, records, _splits(manifest))
    files = {}
    for image, record in records.items():
        path = overlay / record[kind.key]
        if sha256_file(path) != record["sha256"]:
            raise ValueError(f"the {kind.name} differs from its record: {image}")
        files[image] = path
    return files
