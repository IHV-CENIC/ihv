"""Manage CVAT review task creation, asynchronous readiness and frame contracts."""

from dataclasses import dataclass
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from typing import Any

from cvat_sdk import make_client
from vision.cvat.vineyard_labels import SEMANTIC_LABELS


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


@dataclass(frozen=True)
class PreparedReviewTask:
    """Bind a ready CVAT task to its label IDs and existing frame/label pairs.

    Attributes:
        task: SDK task with complete ordered review frames.
        labels: Final class names mapped to task label IDs.
        existing: Annotation pairs retained for resumable imports.
    """

    task: Any
    labels: dict[str, int]
    existing: set[tuple[int, int]]


def prepare_review_task(client, name: str, images: list[str]) -> PreparedReviewTask:
    """Reuse ready task data and recreate only an empty unannotated task.

    Args:
        client: CVAT SDK client in the selected organization.
        name: Exact review task name.
        images: Ordered source frame keys expected in the task.

    Returns:
        Ready task, validated label IDs and current annotation pairs.

    Raises:
        ValueError: If frame count, order or label names differ.
        TimeoutError: If import or empty-task removal does not finish.
    """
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
        raise ValueError(f"CVAT task {task.id} has {task.size} of {len(images)} frames")
    if [Path(frame.name).name for frame in task.get_meta().frames] != [
        Path(key).name for key in images
    ]:
        raise ValueError(f"CVAT task {task.id} review frames differ from source manifest")
    labels, _ = client.api_client.labels_api.list(task_id=task.id, page_size=100)
    ids = {label.name: label.id for label in labels.results}
    if set(ids) != set(SEMANTIC_LABELS):
        raise ValueError(f"CVAT task {task.id} label contract mismatch")
    existing = {(shape.frame, shape.label_id) for shape in task.get_annotations().shapes}
    return PreparedReviewTask(task, ids, existing)
