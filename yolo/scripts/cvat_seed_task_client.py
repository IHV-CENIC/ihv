"""Query and create idempotent CVAT semantic image tasks through the operator CLI."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import json
from pathlib import Path
import subprocess
from typing import Literal


def task_id_by_name(
    cvat_cli: Path,
    task_name: str,
    environment: Mapping[str, str],
) -> int | None:
    """Return the task ID matching one exact name.

    Args:
        cvat_cli: Authenticated CVAT operator wrapper.
        task_name: Exact task name to find.
        environment: Wrapper environment, including its organization selection.

    Returns:
        Existing task ID, or ``None`` when the name has not been imported.

    Raises:
        json.JSONDecodeError: If CVAT emits invalid JSON.
        subprocess.CalledProcessError: If the task listing fails.
    """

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


def create_image_task(
    cvat_cli: Path,
    *,
    labels: Path,
    task_name: str,
    source: Literal["share", "remote"],
    images: Sequence[str],
    segment_size: int,
    environment: Mapping[str, str],
    cloud_storage_id: int | None = None,
) -> int:
    """Submit and verify one quality-100 cached semantic image task.

    Args:
        cvat_cli: Authenticated CVAT operator wrapper.
        labels: CVAT label specification JSON path.
        task_name: Unique task name.
        source: CVAT server-share or remote cloud-storage source kind.
        images: Ordered source paths to import.
        segment_size: Maximum images grouped into each review job.
        environment: Wrapper environment, including its organization selection.
        cloud_storage_id: CVAT cloud-storage ID for a remote source.

    Returns:
        Created task ID from the exact-name listing after CVAT accepts the import.

    Raises:
        RuntimeError: If CVAT accepts the import but does not list the created task.
        ValueError: If the source and cloud-storage ID do not form a valid contract.
        subprocess.CalledProcessError: If CVAT rejects task submission or follow-up listing.
    """

    if source == "remote" and cloud_storage_id is None:
        raise ValueError("remote CVAT image tasks require a cloud storage ID")
    if source == "share" and cloud_storage_id is not None:
        raise ValueError("share CVAT image tasks must not set a cloud storage ID")

    command = [
        str(cvat_cli),
        "task",
        "create",
        "--labels",
        str(labels),
        "--image_quality",
        "100",
        "--segment_size",
        str(segment_size),
        "--sorting-method",
        "predefined",
        "--use_cache",
    ]
    if cloud_storage_id is not None:
        command.extend(("--cloud_storage_id", str(cloud_storage_id)))
    command.extend((task_name, source, *images))
    subprocess.run(command, check=True, env=environment)
    created = task_id_by_name(cvat_cli, task_name, environment)
    if created is None:
        raise RuntimeError("CVAT accepted the import but the new task was not listed")
    return created


__all__ = ["create_image_task", "task_id_by_name"]
