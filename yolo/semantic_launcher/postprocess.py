"""Dispatch candidate derivation and manage verified CVAT review imports."""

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

from yolo.semantic_launcher import candidates
from yolo.semantic_launcher.contracts import FINAL_LABELS, output_prefix
from yolo.semantic_launcher.storage import client as s3_client, read_json as get_json
from yolo.semantic_launcher.storage import write_json as put_json


def cvat_client():
    """Create a CVAT client from worker host and access-token settings.

    Returns:
        SDK client for the HTTPS host selected by ``CVAT_SERVER_HOST``.
    """
    host = "https://" + os.environ["CVAT_SERVER_HOST"].removeprefix("https://")
    return make_client(host, access_token=os.environ["CVAT_ACCESS_TOKEN"])


def task_by_name(client, name: str):
    """Retrieve the first exact-name task from the client's current organization.

    Args:
        client: CVAT SDK client with its organization already selected.
        name: Complete task name to match.

    Returns:
        Retrieved task, or ``None`` when no task has that name.
    """
    for task in client.tasks.list():
        if task.name == name:
            return client.tasks.retrieve(task.id)
    return None


def create_task(client, name: str, images: list[str]):
    """Create an ordered cloud-storage review task and wait for frame metadata.

    Args:
        client: CVAT SDK client used to inspect the imported task.
        name: Name for the task created by ``cvat-cli`` in ``IHVCENIC``.
        images: Ordered share keys from cloud storage 2.

    Returns:
        Task with the expected frame count and complete metadata.

    Raises:
        subprocess.CalledProcessError: If the task creation command fails.
        TimeoutError: If the imported frames do not become ready.
    """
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
    """Wait for a new or resumed CVAT cloud-storage import to seal its frames.

    Args:
        client: CVAT SDK client for task lookup.
        name: Exact task name.
        expected_images: Required task size and metadata frame count.

    Returns:
        Ready task, or ``None`` after 180 checks with ten-second waits.

    Log metadata-read exceptions and keep polling while the import is pending.
    """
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
    """Compare one stored CVAT mask per present class with its exact S3 pixels.

    Args:
        s3: S3 client for candidate downloads.
        task: CVAT task with existing mask annotations.
        ids: Final class names mapped to CVAT label IDs.
        entry: Prepared stream record with segments and review samples.
        prefix: Run output prefix.
        stream: Manifest stream index.

    Returns:
        Checked class names in final-label order, excluding absent classes.

    Raises:
        ValueError: If candidate validation fails or CVAT pixels differ.
    """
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
            candidates.checked_marker(
                s3,
                prefix,
                stream,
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
                    f"CVAT pixel readback mismatch: stream {stream} "
                    f"{label} frame {shape.frame}"
                )
            checked.append(label)
            del masks
            compressed.unlink()
            raw.unlink()
    return checked


def import_review() -> None:
    """Verify run inputs, import review masks, and publish per-stream completion.

    Read the original specification from ``RUN_SPEC_JSON``. Verify every input
    before entering CVAT. Reuse sealed tasks only while their saved identity,
    revision, source ETag, and frame count still match. Resume unsealed imports
    without adding duplicate frame/label pairs. Remove an incomplete task only
    if it has zero frames and no annotations. Check sample pixels before sealing
    each stream, then publish the final run result.

    Raises:
        ValueError: If source, task, label, frame, or mask checks fail.
        TimeoutError: If an import stays incomplete or empty-task removal fails.
        ClientError: If S3 calls fail except for missing stream seals.
    """
    spec = json.loads(os.environ["RUN_SPEC_JSON"])
    prefix = output_prefix(spec["id"])
    s3 = s3_client()
    manifest = get_json(s3, f"{prefix}/manifest.json")
    if (
        manifest["source"]["etag"] != spec["source"]["etag"]
        or manifest["source"]["key"] != spec["source"]["key"]
    ):
        raise ValueError("source identity changed between launch and preparation")
    summary = candidates.verify_all(s3, manifest, prefix)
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
                        candidates.checked_marker(
                            s3,
                            prefix,
                            stream,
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
        candidates.derive_dirt()
    elif action == "import":
        import_review()
    else:
        raise ValueError(action)
