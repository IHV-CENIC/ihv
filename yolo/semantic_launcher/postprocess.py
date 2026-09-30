"""Derive dirt, verify every dense candidate, and import CVAT review frames."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

from botocore.exceptions import ClientError
from cvat_sdk import make_client
from cvat_sdk.api_client import models
from cvat_sdk.core.proxies.annotations import AnnotationUpdateAction
from cvat_sdk.masks import decode_mask, encode_mask
import numpy as np
import zstandard as zstd

from yolo.semantic_launcher.contracts import FINAL_LABELS, GPU_LABELS, output_prefix
from yolo.semantic_launcher.storage import BUCKET, client as s3_client, read_json as get_json
from yolo.semantic_launcher.storage import sha256, write_json as put_json

HEIGHT = WIDTH = 1536
PACKED_WIDTH = HEIGHT * WIDTH // 8


def check_s3_object(s3, record: dict) -> None:
    """Read back and hash one prepared video segment or review frame."""
    obj = s3.get_object(Bucket=BUCKET, Key=record["key"])
    import hashlib

    digest = hashlib.sha256()
    size = 0
    for block in obj["Body"].iter_chunks(chunk_size=4 * 1024 * 1024):
        digest.update(block)
        size += len(block)
    if size != record["bytes"] or digest.hexdigest() != record["sha256"]:
        raise ValueError(f"prepared media checksum mismatch: {record['key']}")


def marker_key(prefix: str, stream: int, segment: int, label: str) -> str:
    return f"{prefix}/candidates/stream{stream}/segment-{segment:03d}/{label}.json"


def checked_marker(
    s3,
    prefix: str,
    stream: int,
    segment: int,
    label: str,
    frames: int,
    *,
    download: Path | None = None,
) -> dict:
    key = marker_key(prefix, stream, segment, label)
    marker = get_json(s3, key)
    expected = {
        "status": "complete",
        "review_status": "unreviewed_candidate",
        "stream": stream,
        "segment": segment,
        "label": label,
        "frames": frames,
        "height": HEIGHT,
        "width": WIDTH,
        "shape": [frames, PACKED_WIDTH],
        "dtype": "uint8",
        "bit_order": "big",
    }
    for field, value in expected.items():
        if marker.get(field) != value:
            raise ValueError(f"invalid {field} in {key}: {marker.get(field)!r}")
    data_key = marker["data_key"]
    if data_key != key.removesuffix(".json") + ".packed.npy.zst":
        raise ValueError(f"invalid data key in {key}")
    if s3.head_object(Bucket=BUCKET, Key=data_key)["ContentLength"] != marker["data_bytes"]:
        raise ValueError(f"mask byte count mismatch: {data_key}")
    if download is not None:
        s3.download_file(BUCKET, data_key, str(download))
        if sha256(download) != marker["sha256"]:
            raise ValueError(f"mask checksum mismatch: {data_key}")
    return marker


def load_mask(compressed: Path, raw: Path, frames: int):
    with compressed.open("rb") as source, raw.open("wb") as target:
        zstd.ZstdDecompressor().copy_stream(source, target)
    masks = np.load(raw, mmap_mode="r")
    if masks.dtype != np.uint8 or masks.shape != (frames, PACKED_WIDTH):
        raise ValueError(f"invalid packed mask array: {compressed}")
    return masks


def derive_dirt() -> None:
    spec = json.loads(os.environ["RUN_SPEC_JSON"])
    prefix = output_prefix(spec["id"])
    stream, segment = (int(x) for x in os.environ["SEGMENT_COORD"].split(":"))
    s3 = s3_client()
    manifest = get_json(s3, f"{prefix}/manifest.json")
    frames = manifest["streams"][stream]["segments"][segment]["frames"]
    with tempfile.TemporaryDirectory(prefix="semantic-dirt-") as temporary:
        work = Path(temporary)
        sources = {}
        masks = {}
        for label in ("bare_soil", "ground_cover"):
            compressed, raw = work / f"{label}.zst", work / f"{label}.npy"
            marker = checked_marker(
                s3, prefix, stream, segment, label, frames, download=compressed
            )
            sources[label] = {"data_key": marker["data_key"], "sha256": marker["sha256"]}
            masks[label] = load_mask(compressed, raw, frames)
        key = marker_key(prefix, stream, segment, "dirt")
        try:
            old = get_json(s3, key)
            if old.get("inputs") == sources:
                checked_marker(s3, prefix, stream, segment, "dirt", frames)
                print(f"reuse {key}", flush=True)
                return
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") not in (
                "404",
                "NoSuchKey",
                "NotFound",
            ):
                raise
        raw = work / "dirt.npy"
        result = np.lib.format.open_memmap(
            raw, mode="w+", dtype=np.uint8, shape=(frames, PACKED_WIDTH)
        )
        positive = 0
        for frame in range(frames):
            packed = np.bitwise_and(
                masks["bare_soil"][frame], np.bitwise_not(masks["ground_cover"][frame])
            )
            result[frame] = packed
            positive += bool(packed.any())
        result.flush()
        del result, masks
        compressed = work / "dirt.zst"
        with raw.open("rb") as source, compressed.open("wb") as target:
            zstd.ZstdCompressor(level=6, threads=2).copy_stream(source, target)
        data_key = key.removesuffix(".json") + ".packed.npy.zst"
        size = compressed.stat().st_size
        digest = sha256(compressed)
        s3.upload_file(str(compressed), BUCKET, data_key)
        if s3.head_object(Bucket=BUCKET, Key=data_key)["ContentLength"] != size:
            raise ValueError(f"dirt upload byte count mismatch: {data_key}")
        put_json(
            s3,
            key,
            {
                "status": "complete",
                "review_status": "unreviewed_candidate",
                "stream": stream,
                "segment": segment,
                "label": "dirt",
                "frames": frames,
                "height": HEIGHT,
                "width": WIDTH,
                "shape": [frames, PACKED_WIDTH],
                "dtype": "uint8",
                "bit_order": "big",
                "data_key": data_key,
                "data_bytes": size,
                "sha256": digest,
                "positive_frames": positive,
                "algorithm": "bare-soil-minus-ground-cover-v1",
                "inputs": sources,
                "source_video": manifest["streams"][stream]["segments"][segment]["media"][
                    "key"
                ],
            },
        )
        print(f"derived stream={stream} segment={segment} frames={frames}", flush=True)


def verify_all(s3, manifest: dict, prefix: str) -> dict:
    """Read and validate every mask array before any CVAT write."""
    summary: dict[str, list[dict]] = {"streams": []}
    with tempfile.TemporaryDirectory(prefix="semantic-verify-") as temporary:
        compressed = Path(temporary) / "mask.zst"
        raw = Path(temporary) / "mask.npy"
        for stream, entry in enumerate(manifest["streams"]):
            count = 0
            for segment, detail in enumerate(entry["segments"]):
                frames = detail["frames"]
                check_s3_object(s3, detail["media"])
                for label in (*GPU_LABELS, "dirt"):
                    marker = checked_marker(
                        s3, prefix, stream, segment, label, frames, download=compressed
                    )
                    if (
                        label == "dirt"
                        and marker.get("algorithm") != "bare-soil-minus-ground-cover-v1"
                    ):
                        raise ValueError("dirt algorithm mismatch")
                    masks = load_mask(compressed, raw, frames)
                    del masks
                    compressed.unlink()
                    raw.unlink()
                    count += 1
                for sample in detail["samples"]:
                    check_s3_object(s3, sample)
            if sum(segment["frames"] for segment in entry["segments"]) != entry["frames"]:
                raise ValueError(f"prepared stream {stream} frame count mismatch")
            summary["streams"].append(
                {
                    "stream": stream,
                    "source_video_ordinal": entry["source_video_ordinal"],
                    "frames": entry["frames"],
                    "segments": len(entry["segments"]),
                    "verified_masks": count,
                }
            )
    return summary


def cvat_client():
    host = "https://" + os.environ["CVAT_SERVER_HOST"].removeprefix("https://")
    return make_client(host, access_token=os.environ["CVAT_ACCESS_TOKEN"])


def task_by_name(client, name: str):
    for task in client.tasks.list():
        if task.name == name:
            return client.tasks.retrieve(task.id)
    return None


def create_task(client, name: str, images: list[str]):
    labels = json.loads(Path("/config/labels.json").read_text())
    with tempfile.TemporaryDirectory(prefix="semantic-labels-") as directory:
        file = Path(directory) / "labels.json"
        file.write_text(json.dumps(labels))
        command = [
            "cvat-cli",
            "--server-host",
            "https://" + os.environ["CVAT_SERVER_HOST"].removeprefix("https://"),
            "--organization",
            "IHVCENIC",
            "task",
            "create",
            "--labels",
            str(file),
            "--image_quality",
            "100",
            "--segment_size",
            "32",
            "--sorting-method",
            "predefined",
            "--use_cache",
            "--cloud_storage_id",
            "2",
            name,
            "share",
            *images,
        ]
        subprocess.run(command, check=True)
    ready = wait_task_ready(client, name, len(images))
    if ready is not None:
        return ready
    raise TimeoutError(f"CVAT task import did not complete: {name}")


def wait_task_ready(client, name: str, expected_images: int):
    """Wait for a new or resumed CVAT cloud-storage import to seal its frames."""
    for _ in range(180):
        task = task_by_name(client, name)
        if task and task.size == expected_images:
            try:
                if len(task.get_meta().frames) == expected_images:
                    return task
            except Exception as exc:
                print(f"CVAT metadata still loading for {name}: {exc}", flush=True)
        time.sleep(10)
    return None


def sampled_pixel_readback(
    s3, task, ids: dict, entry: dict, prefix: str, stream: int
) -> list[str]:
    """Compare one stored CVAT mask per present class with its exact S3 pixels."""
    shapes = task.get_annotations().shapes
    checked = []
    sample_map = {
        sample["image_number"] - 1: (segment_number, segment, sample)
        for segment_number, segment in enumerate(entry["segments"])
        for sample in segment["samples"]
    }
    with tempfile.TemporaryDirectory(prefix="semantic-readback-") as temporary:
        work = Path(temporary)
        for label in FINAL_LABELS:
            shape = next((item for item in shapes if item.label_id == ids[label]), None)
            if shape is None:
                continue
            segment_number, segment, sample = sample_map[shape.frame]
            compressed, raw = work / "mask.zst", work / "mask.npy"
            checked_marker(
                s3,
                prefix,
                stream,
                segment_number,
                label,
                segment["frames"],
                download=compressed,
            )
            masks = load_mask(compressed, raw, segment["frames"])
            expected = (
                np.unpackbits(masks[sample["frame"]], bitorder="big")
                .reshape(HEIGHT, WIDTH)
                .astype(bool)
            )
            actual = decode_mask(shape.points, image_width=WIDTH, image_height=HEIGHT)
            if not np.array_equal(expected, actual):
                raise ValueError(
                    f"CVAT pixel readback mismatch: stream {stream} "
                    f"{label} frame {shape.frame}"
                )
            checked.append(label)
            del masks
            compressed.unlink()
            raw.unlink()
    return checked


def import_review() -> None:
    spec = json.loads(os.environ["RUN_SPEC_JSON"])
    prefix = output_prefix(spec["id"])
    s3 = s3_client()
    manifest = get_json(s3, f"{prefix}/manifest.json")
    if (
        manifest["source"]["etag"] != spec["source"]["etag"]
        or manifest["source"]["key"] != spec["source"]["key"]
    ):
        raise ValueError("source identity changed between launch and preparation")
    summary = verify_all(s3, manifest, prefix)
    put_json(s3, f"{prefix}/verified.json", summary)
    result = {
        "status": "ready_for_review",
        "review_status": "unreviewed_candidate",
        "run_id": spec["id"],
        "revision": spec["revision"],
        "source": manifest["source"],
        "verification": summary,
        "tasks": [],
    }
    with cvat_client() as client:
        client.organization_slug = "IHVCENIC"
        for stream, entry in enumerate(manifest["streams"]):
            images = [
                sample["key"] for segment in entry["segments"] for sample in segment["samples"]
            ]
            name = f"sam3-dense-{spec['id']}-stream{stream}-review"
            seal_key = f"{prefix}/stream{stream}-import.json"
            try:
                seal = get_json(s3, seal_key)
            except ClientError as exc:
                if exc.response.get("Error", {}).get("Code") not in (
                    "404",
                    "NoSuchKey",
                    "NotFound",
                ):
                    raise
                seal = None
            if seal is not None:
                task = task_by_name(client, name)
                if (
                    seal.get("status") != "complete"
                    or seal.get("revision") != spec["revision"]
                    or seal.get("source_etag") != spec["source"]["etag"]
                    or task is None
                    or task.id != seal.get("task", {}).get("task_id")
                    or task.size != len(images)
                ):
                    raise ValueError(f"sealed CVAT task changed: stream {stream}")
                result["tasks"].append(seal["task"])
                print(f"reuse sealed CVAT task stream={stream} task={task.id}", flush=True)
                continue
            task = task_by_name(client, name)
            if task is None:
                task = create_task(client, name, images)
            else:
                ready = wait_task_ready(client, name, len(images))
                if ready is not None:
                    task = ready
                elif task.size == 0 and not task.get_annotations().shapes:
                    task.remove()
                    for _ in range(30):
                        if task_by_name(client, name) is None:
                            break
                        time.sleep(2)
                    else:
                        raise TimeoutError(f"empty CVAT task {task.id} was not removed")
                    task = create_task(client, name, images)
                else:
                    raise TimeoutError(
                        f"CVAT task {task.id} has an incomplete import with data; "
                        "preserve it for operator review"
                    )
            if task.size != len(images):
                raise ValueError(
                    f"CVAT task {task.id} has {task.size} of {len(images)} frames"
                )
            if [Path(frame.name).name for frame in task.get_meta().frames] != [
                Path(key).name for key in images
            ]:
                raise ValueError(
                    f"CVAT task {task.id} review frames differ from source manifest"
                )
            labels, _ = client.api_client.labels_api.list(task_id=task.id, page_size=100)
            ids = {label.name: label.id for label in labels.results}
            if set(ids) != set(FINAL_LABELS):
                raise ValueError(f"CVAT task {task.id} label contract mismatch")
            existing = {
                (shape.frame, shape.label_id) for shape in task.get_annotations().shapes
            }
            added = 0
            with tempfile.TemporaryDirectory(prefix="semantic-import-") as temporary:
                work = Path(temporary)
                for segment, detail in enumerate(entry["segments"]):
                    samples = detail["samples"]
                    indexes = [sample["frame"] for sample in samples]
                    shapes = []
                    for label in FINAL_LABELS:
                        if all(
                            (sample["image_number"] - 1, ids[label]) in existing
                            for sample in samples
                        ):
                            continue
                        compressed, raw = work / "mask.zst", work / "mask.npy"
                        checked_marker(
                            s3,
                            prefix,
                            stream,
                            segment,
                            label,
                            detail["frames"],
                            download=compressed,
                        )
                        masks = load_mask(compressed, raw, detail["frames"])
                        for index, sample in zip(indexes, samples, strict=True):
                            frame = sample["image_number"] - 1
                            if (frame, ids[label]) in existing:
                                continue
                            mask = (
                                np.unpackbits(masks[index], bitorder="big")
                                .reshape(HEIGHT, WIDTH)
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
                    if shapes:
                        task.update_annotations(
                            models.PatchedLabeledDataRequest(shapes=shapes),
                            action=AnnotationUpdateAction.CREATE,
                        )
                        existing.update((shape.frame, shape.label_id) for shape in shapes)
                        added += len(shapes)
                    print(
                        f"imported stream={stream} segment={segment} new={len(shapes)}",
                        flush=True,
                    )
            readback = sampled_pixel_readback(s3, task, ids, entry, prefix, stream)
            task_result = {
                "stream": stream,
                "source_video_ordinal": entry["source_video_ordinal"],
                "task_id": task.id,
                "frames": len(images),
                "annotations": len(task.get_annotations().shapes),
                "added": added,
                "labels": ids,
                "sampled_pixel_readback": readback,
            }
            put_json(
                s3,
                seal_key,
                {
                    "status": "complete",
                    "revision": spec["revision"],
                    "source_etag": spec["source"]["etag"],
                    "task": task_result,
                },
            )
            result["tasks"].append(task_result)
    put_json(s3, f"{prefix}/result.json", result)
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    action = os.environ["POSTPROCESS_ACTION"]
    if action == "derive":
        derive_dirt()
    elif action == "import":
        import_review()
    else:
        raise ValueError(action)
