"""Own the idempotent CVAT semantic image-task lifecycle through the operator CLI.

Source-specific creators supply lazy image plans and declarative presentation policy. This
module owns exact-name lookup, dry-run selection, quality-100 cached creation, post-create
verification, and exact terminal rendering through typed request/presentation contracts.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal


@dataclass(frozen=True)
class CvatImageTaskRequest:
    """Describe one lazily materialized semantic image-task request.

    The image supplier is intentionally lazy so an already-existing task does not trigger
    source discovery, validation, or cluster access.

    Attributes:
        cvat_cli: Authenticated CVAT operator wrapper.
        labels: CVAT label specification JSON path.
        task_name: Unique task name used for idempotent lookup.
        source: CVAT server-share or remote cloud-storage source kind.
        load_images: Produce ordered source paths only when the task is absent.
        segment_size: Maximum images grouped into each review job.
        environment: Wrapper environment, including its organization selection.
        cloud_storage_id: CVAT cloud-storage ID for a remote source.
    """

    cvat_cli: Path
    labels: Path
    task_name: str
    source: Literal["share", "remote"]
    load_images: Callable[[], Sequence[str]]
    segment_size: int
    environment: Mapping[str, str]
    cloud_storage_id: int | None = None


@dataclass(frozen=True)
class CvatImageTaskPresentation:
    """Describe source-specific output around the shared lifecycle.

    Attributes:
        existing_label: Text before the standard existing task ID and name fields.
        created_label: Text before the standard created task ID, name, and image-count fields.
        dry_run_payload: Build the source-specific ordered JSON object from materialized
            images.
    """

    existing_label: str
    created_label: str
    dry_run_payload: Callable[[tuple[str, ...]], Mapping[str, object]]


def run_image_task_cli(
    request: CvatImageTaskRequest,
    presentation: CvatImageTaskPresentation,
    *,
    dry_run: bool,
) -> int:
    """Reuse, plan, or create one image task and render its exact outcome.

    Args:
        request: Typed task, source, environment, and lazy image-materialization contract.
        presentation: Source-specific labels and dry-run JSON projection.
        dry_run: Materialize images without submitting them when the task is absent.

    Returns:
        Zero after reporting an existing task, dry-run plan, or verified creation.

    Raises:
        RuntimeError: If CVAT accepts the import but does not list the created task.
        ValueError: If the source and cloud-storage ID do not form a valid contract.
        json.JSONDecodeError: If CVAT emits invalid JSON.
        subprocess.CalledProcessError: If task listing or submission fails.
    """

    if request.source == "remote" and request.cloud_storage_id is None:
        raise ValueError("remote CVAT image tasks require a cloud storage ID")
    if request.source == "share" and request.cloud_storage_id is not None:
        raise ValueError("share CVAT image tasks must not set a cloud storage ID")

    existing = _task_id_by_name(request)
    if existing is not None:
        print(f"{presentation.existing_label}: id={existing} name={request.task_name}")
        return 0

    images = tuple(request.load_images())
    if dry_run:
        print(json.dumps(presentation.dry_run_payload(images)))
        return 0

    command = [
        str(request.cvat_cli),
        "task",
        "create",
        "--labels",
        str(request.labels),
        "--image_quality",
        "100",
        "--segment_size",
        str(request.segment_size),
        "--sorting-method",
        "predefined",
        "--use_cache",
    ]
    if request.cloud_storage_id is not None:
        command.extend(("--cloud_storage_id", str(request.cloud_storage_id)))
    # CVAT's CLI sends "remote" resources as HTTP URLs. Cloud-storage object paths
    # must use its "share" source so the API receives server_files instead.
    cli_source = "share" if request.cloud_storage_id is not None else request.source
    command.extend((request.task_name, cli_source, *images))
    subprocess.run(command, check=True, env=request.environment)
    created = _task_id_by_name(request)
    if created is None:
        raise RuntimeError("CVAT accepted the import but the new task was not listed")
    print(
        f"{presentation.created_label}: id={created} name={request.task_name} "
        f"images={len(images)}"
    )
    return 0


def _task_id_by_name(request: CvatImageTaskRequest) -> int | None:
    """Return the task ID matching one exact name.

    Args:
        request: Typed task identity, wrapper path, and environment.

    Returns:
        Existing task ID, or ``None`` when the name has not been imported.

    Raises:
        json.JSONDecodeError: If CVAT emits invalid JSON.
        subprocess.CalledProcessError: If the task listing fails.
    """

    result = subprocess.run(
        [str(request.cvat_cli), "task", "ls", "--json"],
        check=True,
        text=True,
        capture_output=True,
        env=request.environment,
    )
    for task in json.loads(result.stdout):
        if task["name"] == request.task_name:
            return int(task["id"])
    return None


__all__ = ["CvatImageTaskPresentation", "CvatImageTaskRequest", "run_image_task_cli"]
