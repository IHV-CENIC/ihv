"""Prepare missing review masks and verify their exact candidate pixels."""

import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from cvat_sdk.api_client import models
from cvat_sdk.masks import decode_mask, encode_mask
from vision.cvat.semantic_launcher import candidates
from vision.cvat.vineyard_labels import SEMANTIC_LABELS


@dataclass(frozen=True)
class ReviewMaskSource:
    """Bind candidate storage and manifest identity for one review stream.

    Attributes:
        s3: S3 client for exact candidate reads.
        entry: Prepared stream record with segment and sample mappings.
        prefix: Run output prefix.
        stream: Manifest stream index.
    """

    s3: Any
    entry: dict
    prefix: str
    stream: int

    def missing_shapes(self, segment: int, ids: dict, existing: set, work: Path) -> list:
        """Prepare nonempty masks absent from the retained annotation pairs.

        Args:
            segment: Manifest segment index.
            ids: Final class names mapped to CVAT label IDs.
            existing: Current frame/label pairs, updated by the caller after each write.
            work: Caller-owned temporary directory for downloaded and mapped arrays.

        Returns:
            SDK mask requests in final-label and sample order. The caller owns writes.

        Raises:
            ValueError: If candidate validation or array geometry fails.
        """
        detail = self.entry["segments"][segment]
        samples = detail["samples"]
        indexes = [sample["frame"] for sample in samples]
        shapes = []
        for label in SEMANTIC_LABELS:
            if all((sample["image_number"] - 1, ids[label]) in existing for sample in samples):
                continue
            compressed, raw = work / "mask.zst", work / "mask.npy"
            candidates.checked_marker(
                self.s3,
                self.prefix,
                self.stream,
                segment,
                label,
                detail["frames"],
                download=compressed,
            )
            masks = candidates.load_mask(compressed, raw, detail["frames"])
            for index, sample in zip(indexes, samples, strict=True):
                frame = sample["image_number"] - 1
                if (frame, ids[label]) in existing:
                    continue
                mask = (
                    np.unpackbits(masks[index], bitorder="big")
                    .reshape(candidates.HEIGHT, candidates.WIDTH)
                    .astype(bool)
                )
                if mask.any():
                    shapes.append(
                        models.LabeledShapeRequest(
                            type="mask",
                            label_id=ids[label],
                            frame=frame,
                            points=encode_mask(mask),
                            source="auto",
                        )
                    )
            del masks
            compressed.unlink()
            raw.unlink()
        return shapes

    def sampled_pixel_readback(self, task, ids: dict) -> list[str]:
        """Compare one retained mask per present class with its exact candidate pixels.

        Args:
            task: CVAT task with existing mask annotations.
            ids: Final class names mapped to task label IDs.

        Returns:
            Checked class names in final-label order, excluding absent classes.

        Raises:
            ValueError: If candidate validation fails or stored pixels differ.
        """
        shapes = task.get_annotations().shapes
        checked = []
        sample_map = {
            sample["image_number"] - 1: (segment_number, segment, sample)
            for segment_number, segment in enumerate(self.entry["segments"])
            for sample in segment["samples"]
        }
        with tempfile.TemporaryDirectory(prefix="semantic-readback-") as temporary:
            work = Path(temporary)
            for label in SEMANTIC_LABELS:
                shape = next((item for item in shapes if item.label_id == ids[label]), None)
                if shape is None:
                    continue
                segment_number, segment, sample = sample_map[shape.frame]
                compressed, raw = work / "mask.zst", work / "mask.npy"
                candidates.checked_marker(
                    self.s3,
                    self.prefix,
                    self.stream,
                    segment_number,
                    label,
                    segment["frames"],
                    download=compressed,
                )
                masks = candidates.load_mask(compressed, raw, segment["frames"])
                expected = (
                    np.unpackbits(masks[sample["frame"]], bitorder="big")
                    .reshape(candidates.HEIGHT, candidates.WIDTH)
                    .astype(bool)
                )
                actual = decode_mask(
                    shape.points, image_width=candidates.WIDTH, image_height=candidates.HEIGHT
                )
                if not np.array_equal(expected, actual):
                    raise ValueError(
                        f"CVAT pixel readback mismatch: stream {self.stream} "
                        f"{label} frame {shape.frame}"
                    )
                checked.append(label)
                del masks
                compressed.unlink()
                raw.unlink()
        return checked
