"""Refine SAM3 I360 canopy candidates and stage evenly spaced CVAT review frames."""

import hashlib
import json
import os
from pathlib import Path
import time

import boto3
from botocore.exceptions import ClientError
import cv2
import numpy as np
import zstandard as zstd

BUCKET = "ihv-cenic"
PREFIX = "_cvat/semantic/i360-p-20260724-161356-001"
STREAM = int(os.environ["STREAM_INDEX"])
SEGMENT = int(os.environ["SEGMENT_INDEX"])
ALGORITHM = "sam3-row-green-v1"
ROOT = Path("/work/refine")
ROOT.mkdir(parents=True, exist_ok=True)
s3 = boto3.client("s3", endpoint_url=os.environ["S3_ENDPOINT_URL"])


def head_size(key):
    try:
        return s3.head_object(Bucket=BUCKET, Key=key)["ContentLength"]
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") in ("404", "NoSuchKey"):
            return None
        raise


def read_json(key):
    return json.loads(s3.get_object(Bucket=BUCKET, Key=key)["Body"].read())


def put_json(key, value):
    s3.put_object(
        Bucket=BUCKET,
        Key=key,
        Body=(json.dumps(value, indent=2, sort_keys=True) + "\n").encode(),
        ContentType="application/json",
    )


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(4 * 1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def wait_for_class(name):
    base = f"{PREFIX}/candidates/stream{STREAM}/segment-{SEGMENT:03d}/{name}"
    marker_key = f"{base}.json"
    while head_size(marker_key) is None:
        print("waiting for class", STREAM, SEGMENT, name, flush=True)
        time.sleep(60)
    marker = read_json(marker_key)
    if marker.get("status") != "complete" or marker.get("frames", 0) < 1:
        raise ValueError((marker_key, marker))
    if head_size(marker["data_key"]) != marker["data_bytes"]:
        raise ValueError(("missing data", marker["data_key"]))
    return marker


def load_mask(name, marker):
    compressed = ROOT / f"{name}.npy.zst"
    raw = ROOT / f"{name}.npy"
    s3.download_file(BUCKET, marker["data_key"], str(compressed))
    if sha256(compressed) != marker["sha256"]:
        raise ValueError(("checksum", marker["data_key"]))
    with compressed.open("rb") as src, raw.open("wb") as dst:
        zstd.ZstdDecompressor().copy_stream(src, dst)
    array = np.load(raw, mmap_mode="r")
    if array.shape != tuple(marker["shape"]):
        raise ValueError((name, array.shape, marker["shape"]))
    return array


def unpack(mask, index, height, width):
    return np.unpackbits(mask[index], bitorder="big").reshape(height, width).astype(bool)


def green_pixels(frame):
    # The row mask confines this deliberately simple color filter to SAM3's vine rows.
    b = frame[:, :, 0].astype(np.int16)
    g = frame[:, :, 1].astype(np.int16)
    r = frame[:, :, 2].astype(np.int16)
    return (g > 45) & (g > r * 0.95) & (g > b * 1.05) & ((g - b) > 12)


def sample_positions(frames):
    return (0, frames // 2, frames - 1)


def overlay(frame, masks):
    result = frame.astype(np.float32)
    for name, bgr in (
        ("sky_road", (235, 120, 35)),
        ("ground_soil", (35, 110, 240)),
        ("trellis_row", (30, 220, 255)),
        ("canopy_refined", (60, 220, 30)),
    ):
        mask = masks[name]
        result[mask] = result[mask] * 0.58 + np.asarray(bgr) * 0.42
    return result.clip(0, 255).astype(np.uint8)


def main():
    if STREAM not in (0, 1) or not 0 <= SEGMENT < 32:
        raise ValueError((STREAM, SEGMENT))
    base = f"{PREFIX}/candidates/stream{STREAM}/segment-{SEGMENT:03d}"
    marker_key = f"{base}/canopy_refined.json"
    old = read_json(marker_key) if head_size(marker_key) is not None else None
    if (
        old
        and old.get("status") == "complete"
        and old.get("algorithm") == ALGORITHM
        and head_size(old["data_key"]) == old["data_bytes"]
    ):
        print("already complete", marker_key, flush=True)
        return
    markers = {
        name: wait_for_class(name)
        for name in ("canopy", "ground_soil", "sky_road", "trellis_row")
    }
    frames = markers["canopy"]["frames"]
    height, width = markers["canopy"]["height"], markers["canopy"]["width"]
    expected_frames = 900 if SEGMENT < 31 else 259
    if frames != expected_frames:
        raise ValueError((SEGMENT, frames, expected_frames))
    if any(
        m["frames"] != frames or (m["height"], m["width"]) != (height, width)
        for m in markers.values()
    ):
        raise ValueError("source mask dimensions differ")
    masks = {name: load_mask(name, marker) for name, marker in markers.items()}
    source_key = f"{PREFIX}/segments/stream{STREAM}/segment-{SEGMENT:03d}.mp4"
    local_video = ROOT / "source.mp4"
    s3.download_file(BUCKET, source_key, str(local_video))
    capture = cv2.VideoCapture(str(local_video))
    if not capture.isOpened() or int(capture.get(cv2.CAP_PROP_FRAME_COUNT)) != frames:
        raise ValueError((source_key, "frame count mismatch"))
    packed = np.lib.format.open_memmap(
        ROOT / "canopy_refined.npy",
        mode="w+",
        dtype=np.uint8,
        shape=(frames, (height * width + 7) // 8),
    )
    samples = []
    pixel_counts = []
    sample_indexes = sample_positions(frames)
    for index in range(frames):
        good, frame = capture.read()
        if not good or frame.shape[:2] != (height, width):
            raise ValueError((source_key, index, "decode failed"))
        row = unpack(masks["trellis_row"], index, height, width)
        raw_canopy = unpack(masks["canopy"], index, height, width)
        derived = raw_canopy | (row & green_pixels(frame))
        packed[index] = np.packbits(derived.reshape(-1), bitorder="big")
        pixel_counts.append(int(derived.sum()))
        if index in sample_indexes:
            ordinal = sample_indexes.index(index)
            global_index = SEGMENT * 900 + index
            image_number = SEGMENT * 3 + ordinal + 1
            frame_key = (
                f"{PREFIX}/review/stream{STREAM}/frames/raw-fisheye-{image_number:06d}.png"
            )
            overlay_key = (
                f"{PREFIX}/review/stream{STREAM}/overlays/raw-fisheye-{image_number:06d}.jpg"
            )
            image_path = ROOT / f"raw-fisheye-{image_number:06d}.png"
            overlay_path = ROOT / f"overlay-{image_number:06d}.jpg"
            if not cv2.imwrite(str(image_path), frame, [cv2.IMWRITE_PNG_COMPRESSION, 3]):
                raise RuntimeError(image_path)
            sample_masks = {
                name: unpack(masks[name], index, height, width)
                for name in ("ground_soil", "sky_road", "trellis_row")
            }
            sample_masks["canopy_refined"] = derived
            if not cv2.imwrite(
                str(overlay_path), overlay(frame, sample_masks), [cv2.IMWRITE_JPEG_QUALITY, 90]
            ):
                raise RuntimeError(overlay_path)
            s3.upload_file(
                str(image_path), BUCKET, frame_key, ExtraArgs={"ContentType": "image/png"}
            )
            s3.upload_file(
                str(overlay_path), BUCKET, overlay_key, ExtraArgs={"ContentType": "image/jpeg"}
            )
            samples.append(
                {
                    "image_number": image_number,
                    "frame": index,
                    "global_frame": global_index,
                    "time_seconds": round(global_index * 1001 / 30000, 3),
                    "frame_key": frame_key,
                    "overlay_key": overlay_key,
                }
            )
        if index % 150 == 0:
            print("refined", STREAM, SEGMENT, index, frames, flush=True)
    capture.release()
    packed.flush()
    del packed
    data_key = f"{base}/canopy_refined.packed.npy.zst"
    compressed = ROOT / "canopy_refined.npy.zst"
    with (ROOT / "canopy_refined.npy").open("rb") as src, compressed.open("wb") as dst:
        zstd.ZstdCompressor(level=6, threads=2).copy_stream(src, dst)
    digest = sha256(compressed)
    s3.upload_file(str(compressed), BUCKET, data_key)
    size = compressed.stat().st_size
    if head_size(data_key) != size:
        raise ValueError(("upload size mismatch", data_key))
    metadata = {
        "status": "complete",
        "review_status": "unreviewed_candidate",
        "algorithm": ALGORITHM,
        "rule": "raw_canopy OR (row_of_vines AND green_pixels)",
        "green_thresholds": {
            "G_min_exclusive": 45,
            "G_over_R": 0.95,
            "G_over_B": 1.05,
            "G_minus_B": 12,
        },
        "stream": STREAM,
        "segment": SEGMENT,
        "frames": frames,
        "height": height,
        "width": width,
        "shape": [frames, (height * width + 7) // 8],
        "dtype": "uint8",
        "bit_order": "big",
        "data_key": data_key,
        "data_bytes": size,
        "sha256": digest,
        "inputs": {
            name: {"data_key": marker["data_key"], "sha256": marker["sha256"]}
            for name, marker in markers.items()
        },
        "positive_frames": sum(count > 0 for count in pixel_counts),
        "mean_coverage": round(sum(pixel_counts) / (frames * height * width), 6),
        "pixel_counts": pixel_counts,
        "samples": samples,
    }
    put_json(marker_key, metadata)
    print("COMPLETE", STREAM, SEGMENT, metadata["mean_coverage"], flush=True)


if __name__ == "__main__":
    main()
