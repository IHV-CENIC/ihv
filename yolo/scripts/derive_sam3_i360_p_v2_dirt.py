"""Split bare dirt from dry ground cover in the dense I360 candidate masks."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import time

import boto3
from botocore.exceptions import ClientError
import numpy as np
import zstandard as zstd


BUCKET = "ihv-cenic"
SOURCE_PREFIX = "_cvat/semantic/i360-p-20260724-161356-001"
OUTPUT_PREFIX = "_cvat/semantic/i360-p-20260724-161356-001-v2"
ALGORITHM = "bare-soil-minus-dry-grass-v1"
STREAM = int(os.environ["STREAM_INDEX"])
SEGMENT = int(os.environ["SEGMENT_INDEX"])
WORK = Path("/work/derive")
WORK.mkdir(parents=True, exist_ok=True)
S3 = boto3.client("s3", endpoint_url=os.environ["S3_ENDPOINT_URL"])


def object_size(key: str) -> int | None:
    """Get a published object size, or report that the object is absent."""
    try:
        return S3.head_object(Bucket=BUCKET, Key=key)["ContentLength"]
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") in ("404", "NoSuchKey"):
            return None
        raise


def read_json(key: str) -> dict:
    """Read one completed candidate marker."""
    return json.loads(S3.get_object(Bucket=BUCKET, Key=key)["Body"].read())


def sha256(path: Path) -> str:
    """Hash the exact compressed bytes downloaded or uploaded."""
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(4 * 1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def wait_for_marker(prefix: str, label: str) -> dict:
    """Wait for one source mask and validate its completion marker."""
    key = f"{prefix}/candidates/stream{STREAM}/segment-{SEGMENT:03d}/{label}.json"
    while object_size(key) is None:
        print("waiting for", key, flush=True)
        time.sleep(60)
    marker = read_json(key)
    if marker.get("status") != "complete" or marker.get("frames", 0) < 1:
        raise ValueError(f"incomplete source marker: {key}")
    if object_size(marker["data_key"]) != marker["data_bytes"]:
        raise ValueError(f"missing source data: {marker['data_key']}")
    return marker


def load_array(label: str, marker: dict) -> np.memmap:
    """Download, verify, and memory-map one packed mask array."""
    compressed = WORK / f"{label}.npy.zst"
    raw = WORK / f"{label}.npy"
    S3.download_file(BUCKET, marker["data_key"], str(compressed))
    if sha256(compressed) != marker["sha256"]:
        raise ValueError(f"source checksum mismatch: {marker['data_key']}")
    with compressed.open("rb") as source, raw.open("wb") as target:
        zstd.ZstdDecompressor().copy_stream(source, target)
    array = np.load(raw, mmap_mode="r")
    if tuple(array.shape) != tuple(marker["shape"]) or array.dtype != np.uint8:
        raise ValueError(f"source array mismatch: {marker['data_key']}")
    return array


def main() -> None:
    """Publish one per-frame dirt mask with both source hashes in its marker."""
    if STREAM not in (0, 1) or not 0 <= SEGMENT < 32:
        raise ValueError((STREAM, SEGMENT))
    bare = wait_for_marker(SOURCE_PREFIX, "ground_soil")
    cover = wait_for_marker(OUTPUT_PREFIX, "ground_cover")
    expected_frames = 900 if SEGMENT < 31 else 259
    if any(
        marker["frames"] != expected_frames
        or marker["height"] != 1536
        or marker["width"] != 1536
        or marker["shape"] != [expected_frames, 294912]
        for marker in (bare, cover)
    ):
        raise ValueError(f"source dimensions differ in stream {STREAM} segment {SEGMENT}")
    inputs = {
        "bare_soil": {"data_key": bare["data_key"], "sha256": bare["sha256"]},
        "ground_cover": {"data_key": cover["data_key"], "sha256": cover["sha256"]},
    }
    base = f"{OUTPUT_PREFIX}/candidates/stream{STREAM}/segment-{SEGMENT:03d}/dirt"
    marker_key = f"{base}.json"
    if object_size(marker_key) is not None:
        old = read_json(marker_key)
        if (
            old.get("status") == "complete"
            and old.get("algorithm") == ALGORITHM
            and old.get("inputs") == inputs
            and object_size(old["data_key"]) == old["data_bytes"]
        ):
            print("already complete", marker_key, flush=True)
            return
    bare_array = load_array("bare", bare)
    cover_array = load_array("cover", cover)
    raw = WORK / "dirt.npy"
    result = np.lib.format.open_memmap(
        raw, mode="w+", dtype=np.uint8, shape=(expected_frames, 294912)
    )
    popcount = np.unpackbits(np.arange(256, dtype=np.uint8)[:, None], axis=1).sum(axis=1)
    positive_frames = 0
    total_pixels = 0
    removed_pixels = 0
    for frame in range(expected_frames):
        dirt = np.bitwise_and(bare_array[frame], np.bitwise_not(cover_array[frame]))
        overlap = np.bitwise_and(bare_array[frame], cover_array[frame])
        pixels = int(popcount[dirt].sum())
        removed_pixels += int(popcount[overlap].sum())
        result[frame] = dirt
        positive_frames += pixels > 0
        total_pixels += pixels
    result.flush()
    del result, bare_array, cover_array
    compressed = WORK / "dirt.npy.zst"
    with raw.open("rb") as source, compressed.open("wb") as target:
        zstd.ZstdCompressor(level=6, threads=2).copy_stream(source, target)
    size = compressed.stat().st_size
    digest = sha256(compressed)
    data_key = f"{base}.packed.npy.zst"
    S3.upload_file(str(compressed), BUCKET, data_key)
    if object_size(data_key) != size:
        raise ValueError(f"upload size mismatch: {data_key}")
    marker = {
        "status": "complete",
        "review_status": "unreviewed_candidate",
        "stream": STREAM,
        "segment": SEGMENT,
        "label": "dirt",
        "prompt": "bare soil minus dry grass",
        "algorithm": ALGORITHM,
        "inputs": inputs,
        "source_video": f"{SOURCE_PREFIX}/segments/stream{STREAM}/segment-{SEGMENT:03d}.mp4",
        "frames": expected_frames,
        "height": 1536,
        "width": 1536,
        "shape": [expected_frames, 294912],
        "dtype": "uint8",
        "bit_order": "big",
        "data_key": data_key,
        "data_bytes": size,
        "sha256": digest,
        "positive_frames": positive_frames,
        "mean_coverage": round(total_pixels / (expected_frames * 1536 * 1536), 6),
        "removed_overlap_pixels": removed_pixels,
    }
    S3.put_object(
        Bucket=BUCKET,
        Key=marker_key,
        Body=(json.dumps(marker, indent=2, sort_keys=True) + "\n").encode(),
        ContentType="application/json",
    )
    print("COMPLETE", STREAM, SEGMENT, marker["mean_coverage"], flush=True)


if __name__ == "__main__":
    main()
