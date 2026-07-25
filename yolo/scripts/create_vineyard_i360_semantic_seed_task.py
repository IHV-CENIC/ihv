#!/usr/bin/env python3
"""Create an idempotent raw-I360 semantic task from sampled fisheye PNG files.

Run the standalone frame-sampler Job first. It decodes the original source once,
publishes lossless PNG frames to the CVAT output S3 storage, and records the
sampling contract in a manifest. This creator then imports those image files;
it never asks CVAT's video importer to decode the high-resolution `.insv`.

Examples:
    $ yolo/scripts/create_vineyard_i360_semantic_seed_task.py --dry-run
    {"task": "vineyard-semantic-seed-i360-fisheye-20260717-images-v1", "images": 178}
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TASK_NAME = "vineyard-semantic-seed-i360-fisheye-20260717-images-v1"
DEFAULT_FRAME_PREFIX = "seed/i360/VID_20260717_164253_00_006-fisheye-v1/frames"
DEFAULT_FRAME_COUNT = 178
DEFAULT_SEGMENT_SIZE = 60
DEFAULT_CLOUD_STORAGE_ID = 2


def task_by_name(cvat_cli: Path, task_name: str, environment: dict[str, str]) -> int | None:
    """Return an existing task ID for an exact name, avoiding duplicate imports."""
    result = subprocess.run(
        [str(cvat_cli), "task", "ls", "--json"],
        check=True,
        text=True,
        capture_output=True,
        env=environment,
    )
    for task in json.loads(result.stdout):
        if task["name"] == task_name:
            return int(task["id"])
    return None


def frame_paths(prefix: str, count: int) -> list[str]:
    """Return the exact ordered PNG paths published by the sampler Job."""
    if count <= 0:
        raise ValueError("frame count must be positive")
    normalized_prefix = prefix.strip("/")
    if not normalized_prefix:
        raise ValueError("frame prefix must not be empty")
    return [
        f"{normalized_prefix}/raw-fisheye-{index:06d}.png"
        for index in range(1, count + 1)
    ]


def main() -> int:
    """Create the cloud-storage image task, or report an existing task."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--organization", default="IHVCENIC")
    parser.add_argument("--task-name", default=DEFAULT_TASK_NAME)
    parser.add_argument("--frame-prefix", default=DEFAULT_FRAME_PREFIX)
    parser.add_argument("--frame-count", type=int, default=DEFAULT_FRAME_COUNT)
    parser.add_argument("--segment-size", type=int, default=DEFAULT_SEGMENT_SIZE)
    parser.add_argument("--cloud-storage-id", type=int, default=DEFAULT_CLOUD_STORAGE_ID)
    parser.add_argument("--dry-run", action="store_true")
    arguments = parser.parse_args()
    if arguments.segment_size <= 0:
        raise ValueError("segment size must be positive")
    if arguments.cloud_storage_id <= 0:
        raise ValueError("cloud storage ID must be positive")

    cvat_cli = REPO_ROOT / "yolo" / "scripts" / "cvat_cli.sh"
    labels = REPO_ROOT / "yolo" / "vineyard-semantic.cvat-labels.json"
    environment = os.environ | {"CVAT_ORGANIZATION": arguments.organization}
    existing = task_by_name(cvat_cli, arguments.task_name, environment)
    if existing is not None:
        print(
            "CVAT I360 semantic seed task already exists: "
            f"id={existing} name={arguments.task_name}"
        )
        return 0

    frames = frame_paths(arguments.frame_prefix, arguments.frame_count)
    if arguments.dry_run:
        print(
            json.dumps(
                {
                    "task": arguments.task_name,
                    "cloud_storage_id": arguments.cloud_storage_id,
                    "images": len(frames),
                    "first": frames[0],
                    "last": frames[-1],
                }
            )
        )
        return 0

    subprocess.run(
        [
            str(cvat_cli),
            "task",
            "create",
            "--labels",
            str(labels),
            "--image_quality",
            "100",
            "--segment_size",
            str(arguments.segment_size),
            "--sorting-method",
            "predefined",
            "--use_cache",
            "--cloud_storage_id",
            str(arguments.cloud_storage_id),
            arguments.task_name,
            "remote",
            *frames,
        ],
        check=True,
        env=environment,
    )
    created = task_by_name(cvat_cli, arguments.task_name, environment)
    if created is None:
        raise RuntimeError("CVAT accepted the import but the new task was not listed")
    print(
        f"created CVAT I360 semantic seed task: id={created} name={arguments.task_name} "
        f"images={len(frames)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
