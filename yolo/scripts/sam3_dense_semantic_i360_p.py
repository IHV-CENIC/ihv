"""Resumable SAM3 candidate masks for every frame in one I360 video stream.

Each class/segment artifact is a Zstandard-compressed NumPy array of packed
bits. The companion JSON is written last and is the completion marker.
"""

import gc
import hashlib
import json
import os
from pathlib import Path
import time

import boto3
from botocore.exceptions import ClientError
import cv2
import numpy as np
import torch
import zstandard as zstd
from sam3.model_builder import build_sam3_video_predictor

BUCKET = "ihv-cenic"
PREFIX = "_cvat/semantic/i360-p-20260724-161356-001"
STREAM = int(os.environ["STREAM_INDEX"])
MODEL_COMMIT = "2345a4ad109ac29c569da749c91d84f10dc08c40"
PROMPTS = {
    "canopy": "vines",
    "ground_soil": "bare soil",
    "sky_road": "blue sky",
    "trellis_row": "row of vines",
}
WORK = Path("/work/semantic")
WORK.mkdir(parents=True, exist_ok=True)
s3 = boto3.client("s3", endpoint_url=os.environ["S3_ENDPOINT_URL"])


def read_json(key):
    return json.loads(s3.get_object(Bucket=BUCKET, Key=key)["Body"].read())


def object_size(key):
    try:
        return s3.head_object(Bucket=BUCKET, Key=key)["ContentLength"]
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") in ("404", "NoSuchKey"):
            return None
        raise


def publish_json(key, value):
    s3.put_object(
        Bucket=BUCKET,
        Key=key,
        Body=(json.dumps(value, sort_keys=True, indent=2) + "\n").encode(),
        ContentType="application/json",
    )


def masks_to_binary(masks, height, width):
    if isinstance(masks, torch.Tensor):
        masks = masks.detach().cpu().numpy()
    masks = np.asarray(masks)
    if masks.size == 0:
        return np.zeros((height, width), dtype=bool)
    if masks.ndim == 4 and masks.shape[1] == 1:
        masks = masks[:, 0]
    if masks.ndim != 3 or masks.shape[1:] != (height, width):
        raise ValueError(f"unexpected mask shape {masks.shape}; expected N,{height},{width}")
    return np.any(masks, axis=0)


def save_class(predictor, session_id, segment, label, prompt, frames, height, width):
    base = f"{PREFIX}/candidates/stream{STREAM}/segment-{segment:03d}/{label}"
    data_key = f"{base}.packed.npy.zst"
    marker_key = f"{base}.json"
    if object_size(marker_key) is not None and object_size(data_key) is not None:
        old = read_json(marker_key)
        if (
            old.get("frames") == frames
            and old.get("prompt") == prompt
            and old.get("status") == "complete"
        ):
            print("skip completed", base, flush=True)
            return old
    packed_width = (height * width + 7) // 8
    raw = WORK / f"stream{STREAM}-segment{segment:03d}-{label}.npy"
    compressed = WORK / f"stream{STREAM}-segment{segment:03d}-{label}.npy.zst"
    pixels = np.lib.format.open_memmap(
        raw, mode="w+", dtype=np.uint8, shape=(frames, packed_width)
    )
    pixels[:] = 0
    predictor.reset_session(session_id)
    first = predictor.add_prompt(session_id, 0, text=prompt)
    output = first["outputs"]
    ids = output.get("out_obj_ids")
    initial_objects = len(ids) if ids is not None else None
    positive_frames = 0
    total_pixels = 0
    visited = set()
    responses = predictor.propagate_in_video(
        session_id,
        propagation_direction="forward",
        evict_cached_frame_outputs=True,
    )
    for response in responses:
        index = response["frame_index"]
        if index in visited or index < 0 or index >= frames:
            raise ValueError(f"bad frame index: {index}")
        visited.add(index)
        mask = masks_to_binary(response["outputs"]["out_binary_masks"], height, width)
        count = int(mask.sum())
        positive_frames += bool(count)
        total_pixels += count
        pixels[index] = np.packbits(mask.reshape(-1))
        if index % 100 == 0:
            print(
                f"stream={STREAM} segment={segment} class={label} frame={index}/{frames}",
                flush=True,
            )
    if len(visited) != frames:
        raise ValueError(f"propagated {len(visited)} of {frames} frames for {label}")
    pixels.flush()
    del pixels
    with raw.open("rb") as src, compressed.open("wb") as dst:
        zstd.ZstdCompressor(level=6, threads=2).copy_stream(src, dst)
    size = compressed.stat().st_size
    hasher = hashlib.sha256()
    with compressed.open("rb") as source:
        while chunk := source.read(4 * 1024 * 1024):
            hasher.update(chunk)
    digest = hasher.hexdigest()
    s3.upload_file(str(compressed), BUCKET, data_key)
    if object_size(data_key) != size:
        raise RuntimeError(f"upload size mismatch for {data_key}")
    metadata = {
        "status": "complete",
        "review_status": "unreviewed_candidate",
        "stream": STREAM,
        "segment": segment,
        "label": label,
        "prompt": prompt,
        "model": "facebook/sam3",
        "model_commit": MODEL_COMMIT,
        "checkpoint": "_cvat/models/sam3/sam3.pt",
        "source_video": f"{PREFIX}/segments/stream{STREAM}/segment-{segment:03d}.mp4",
        "frames": frames,
        "height": height,
        "width": width,
        "shape": [frames, packed_width],
        "dtype": "uint8",
        "bit_order": "big",
        "data_key": data_key,
        "data_bytes": size,
        "sha256": digest,
        "initial_objects": initial_objects,
        "positive_frames": positive_frames,
        "mean_coverage": round(total_pixels / (frames * height * width), 6),
    }
    publish_json(marker_key, metadata)
    raw.unlink()
    compressed.unlink()
    print("complete", base, metadata["mean_coverage"], flush=True)
    return metadata


def main():
    assert STREAM in (0, 1)
    assert torch.cuda.is_available(), "SAM3 needs a CUDA GPU"
    print("GPU", torch.cuda.get_device_name(0), flush=True)
    count = int(os.environ.get("EXPECTED_SEGMENTS", "32"))
    first_segment = int(os.environ.get("SEGMENT_START", "0"))
    end_segment = int(os.environ.get("SEGMENT_END", str(count)))
    if not 0 <= first_segment < end_segment <= count:
        raise ValueError((first_segment, end_segment, count))
    predictor = build_sam3_video_predictor(checkpoint_path="/work/sam3.pt", gpus_to_use=[0])
    results = []
    for segment in range(first_segment, end_segment):
        source_key = f"{PREFIX}/segments/stream{STREAM}/segment-{segment:03d}.mp4"
        local = WORK / f"stream{STREAM}-segment-{segment:03d}.mp4"
        while object_size(source_key) is None:
            print("waiting for sealed media", STREAM, segment, flush=True)
            time.sleep(30)
        s3.download_file(BUCKET, source_key, str(local))
        cap = cv2.VideoCapture(str(local))
        if not cap.isOpened():
            raise RuntimeError(f"cannot read {source_key}")
        frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        cap.release()
        if frames < 1 or (width, height) != (1536, 1536):
            raise ValueError((source_key, frames, width, height))
        print("segment", STREAM, segment, frames, flush=True)
        session_id = predictor.start_session(
            str(local), offload_video_to_cpu=True, offload_state_to_cpu=True
        )["session_id"]
        try:
            class_results = []
            for label, prompt in PROMPTS.items():
                class_results.append(
                    save_class(
                        predictor, session_id, segment, label, prompt, frames, height, width
                    )
                )
            results.append({"segment": segment, "frames": frames, "classes": class_results})
        finally:
            predictor.close_session(session_id)
            local.unlink()
            gc.collect()
    predictor.shutdown()
    publish_json(
        f"{PREFIX}/candidates/stream{STREAM}/shard-{first_segment:03d}-{end_segment:03d}.json",
        {
            "status": "complete",
            "stream": STREAM,
            "first_segment": first_segment,
            "end_segment_exclusive": end_segment,
            "segments": end_segment - first_segment,
            "frames": sum(x["frames"] for x in results),
            "classes": list(PROMPTS),
            "review_status": "unreviewed_candidate",
        },
    )
    print("SHARD COMPLETE", STREAM, first_segment, end_segment, flush=True)


if __name__ == "__main__":
    main()
