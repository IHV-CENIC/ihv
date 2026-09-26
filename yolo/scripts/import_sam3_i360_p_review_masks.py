"""Import sampled dense SAM3 masks as editable CVAT review annotations.

The full per-frame candidates remain in S3. This imports three frames from each
30-second segment into a matching 96-image CVAT review task, one stream at a time.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import boto3
from cvat_sdk import make_client
from cvat_sdk.api_client import models
from cvat_sdk.core.proxies.annotations import AnnotationUpdateAction
from cvat_sdk.masks import encode_mask
import numpy as np
import zstandard as zstd


BUCKET = "ihv-cenic"
PREFIX = "_cvat/semantic/i360-p-20260724-161356-001"
V2_PREFIX = f"{PREFIX}-v2"
LABEL_SOURCES = {
    "canopy": (PREFIX, "canopy_refined"),
    "ground_soil": (PREFIX, "ground_soil"),
    "sky_road": (PREFIX, "sky_road"),
    "trellis_row": (PREFIX, "trellis_row"),
}
V2_LABEL_SOURCES = {
    "canopy": (PREFIX, "canopy_refined"),
    "sky": (PREFIX, "sky_road"),
    "dirt": (V2_PREFIX, "dirt"),
    "ground_cover": (V2_PREFIX, "ground_cover"),
    "pole": (V2_PREFIX, "pole"),
    "fence_post": (V2_PREFIX, "fence_post"),
    "trunk": (V2_PREFIX, "trunk"),
    "pipe": (V2_PREFIX, "pipe"),
    "cluster": (V2_PREFIX, "cluster"),
    "human": (V2_PREFIX, "human"),
    "vehicle": (V2_PREFIX, "vehicle"),
}


def secret_data(name: str) -> dict[str, str]:
    raw = json.loads(
        subprocess.check_output(
            ["kubectl", "-n", "ihv-cenic", "get", "secret", name, "-o", "json"],
            text=True,
        )
    )["data"]
    return {key: base64.b64decode(value).decode() for key, value in raw.items()}


def read_marker(s3, stream: int, segment: int, name: str, prefix: str = PREFIX) -> dict:
    key = f"{prefix}/candidates/stream{stream}/segment-{segment:03d}/{name}.json"
    return json.loads(s3.get_object(Bucket=BUCKET, Key=key)["Body"].read())


def sampled_masks(s3, marker: dict, sample_indexes: list[int], temp_dir: Path):
    compressed = temp_dir / "masks.npy.zst"
    raw = temp_dir / "masks.npy"
    s3.download_file(BUCKET, marker["data_key"], str(compressed))
    if hashlib.sha256(compressed.read_bytes()).hexdigest() != marker["sha256"]:
        raise ValueError(f"mask checksum mismatch: {marker['data_key']}")
    with compressed.open("rb") as source, raw.open("wb") as target:
        zstd.ZstdDecompressor().copy_stream(source, target)
    array = np.load(raw, mmap_mode="r")
    if tuple(array.shape) != tuple(marker["shape"]):
        raise ValueError(f"mask shape mismatch: {marker['data_key']}")
    height, width = marker["height"], marker["width"]
    result = [
        np.unpackbits(array[index], bitorder="big").reshape(height, width).astype(bool)
        for index in sample_indexes
    ]
    del array
    compressed.unlink()
    raw.unlink()
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-id", type=int, required=True)
    parser.add_argument("--stream", type=int, choices=(0, 1), required=True)
    parser.add_argument("--segments", type=int, default=32)
    parser.add_argument("--version", choices=("v1", "v2"), default="v1")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.segments <= 32:
        raise ValueError("segments must be between 1 and 32")
    label_sources = V2_LABEL_SOURCES if args.version == "v2" else LABEL_SOURCES
    s3_secret = secret_data("s3-credentials")
    s3 = boto3.client(
        "s3",
        endpoint_url="https://s3-west.nrp-nautilus.io",
        aws_access_key_id=s3_secret["AWS_ACCESS_KEY_ID"],
        aws_secret_access_key=s3_secret["AWS_SECRET_ACCESS_KEY"],
    )
    cvat_secret = secret_data("cvat-cli-access")
    host = f"https://{cvat_secret['server-host']}"
    with make_client(host, access_token=cvat_secret["access-token"]) as client:
        client.organization_slug = "IHVCENIC"
        task = client.tasks.retrieve(args.task_id)
        expected_name_part = f"stream{args.stream}-review"
        if args.version == "v2":
            expected_name_part += "-v2"
        if task.size != args.segments * 3 or expected_name_part not in task.name:
            raise ValueError(f"unexpected CVAT review task: {task.id} {task.name} {task.size}")
        meta = task.get_meta()
        expected_names = [
            f"raw-fisheye-{index:06d}.png" for index in range(1, args.segments * 3 + 1)
        ]
        if [Path(frame.name).name for frame in meta.frames] != expected_names:
            raise ValueError("CVAT review frames are not in expected order")
        labels, _ = client.api_client.labels_api.list(task_id=task.id, page_size=100)
        label_ids = {label.name: label.id for label in labels.results}
        if set(label_ids) != set(label_sources):
            raise ValueError(f"unexpected CVAT labels: {label_ids}")
        existing = {(shape.frame, shape.label_id) for shape in task.get_annotations().shapes}
        created = 0
        for segment in range(args.segments):
            refined = read_marker(s3, args.stream, segment, "canopy_refined")
            if (
                refined.get("status") != "complete"
                or refined.get("review_status") != "unreviewed_candidate"
            ):
                raise ValueError(
                    f"refined segment is incomplete: stream {args.stream}, segment {segment}"
                )
            samples = refined["samples"]
            expected_numbers = [segment * 3 + index for index in (1, 2, 3)]
            if (
                len(samples) != 3
                or [sample["image_number"] for sample in samples] != expected_numbers
            ):
                raise ValueError(f"unexpected sample mapping in segment {segment}")
            shapes = []
            sample_indexes = [sample["frame"] for sample in samples]
            with TemporaryDirectory(prefix="sam3-review-") as directory:
                temp_dir = Path(directory)
                for label, (prefix, source) in label_sources.items():
                    marker = (
                        refined
                        if (prefix, source) == (PREFIX, "canopy_refined")
                        else read_marker(s3, args.stream, segment, source, prefix)
                    )
                    if (
                        marker.get("status") != "complete"
                        or marker["frames"] != refined["frames"]
                    ):
                        raise ValueError(
                            f"incomplete source mask: stream {args.stream}, "
                            f"segment {segment}, {source}"
                        )
                    missing = [
                        index
                        for index, sample in enumerate(samples)
                        if (sample["image_number"] - 1, label_ids[label]) not in existing
                    ]
                    if not missing:
                        continue
                    masks = sampled_masks(s3, marker, sample_indexes, temp_dir)
                    for index in missing:
                        bitmap = masks[index]
                        if not bitmap.any():
                            continue
                        frame = samples[index]["image_number"] - 1
                        shapes.append(
                            models.LabeledShapeRequest(
                                type="mask",
                                label_id=label_ids[label],
                                frame=frame,
                                points=encode_mask(bitmap),
                                source="auto",
                            )
                        )
            if shapes and not args.dry_run:
                task.update_annotations(
                    models.PatchedLabeledDataRequest(shapes=shapes),
                    action=AnnotationUpdateAction.CREATE,
                )
                existing.update((shape.frame, shape.label_id) for shape in shapes)
            created += len(shapes)
            print(f"segment={segment:02d} proposed_masks={len(shapes)}", flush=True)
        if not args.dry_run:
            annotations = task.get_annotations().shapes
            print(f"task={task.id} created={created} total_shapes={len(annotations)}")
        else:
            print(f"task={task.id} dry_run_proposed_masks={created}")


if __name__ == "__main__":
    main()
