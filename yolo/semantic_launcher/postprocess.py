"""Dispatch candidate derivation and manage verified CVAT review imports."""

from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile

from botocore.exceptions import ClientError
from cvat_sdk.api_client import models
from cvat_sdk.core.proxies.annotations import AnnotationUpdateAction

from yolo.semantic_launcher import candidates, review_tasks
from yolo.semantic_launcher.review_masks import ReviewMaskSource
from yolo.semantic_launcher.contracts import output_prefix
from yolo.semantic_launcher.storage import client as s3_client, read_json as get_json
from yolo.semantic_launcher.storage import write_json as put_json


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
    with review_tasks.cvat_client() as client:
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
                task = review_tasks.task_by_name(client, name)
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
            prepared = review_tasks.prepare_review_task(client, name, images)
            task, ids, existing = prepared.task, prepared.labels, prepared.existing
            mask_source = ReviewMaskSource(s3, entry, prefix, stream)
            added = 0
            with tempfile.TemporaryDirectory(prefix="semantic-import-") as temporary:
                work = Path(temporary)
                for segment, _detail in enumerate(entry["segments"]):
                    shapes = mask_source.missing_shapes(segment, ids, existing, work)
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
            readback = mask_source.sampled_pixel_readback(task, ids)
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
