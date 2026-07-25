#!/usr/bin/env python3
"""Create one idempotent, date-diverse CVAT semantic seed-label task.

The creator discovers rectilinear RGB imagery through CVAT's read-only server share, samples
each configured flight evenly, and delegates task creation to the authenticated CLI wrapper.
It never duplicates a task with the configured name.

Examples:
    $ yolo/scripts/create_vineyard_semantic_seed_task.py --dry-run
    {"task": "vineyard-semantic-seed-m3m-202603-202605-202607-v1", "images": 180, "flights": 3}
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
CVAT_SHARE_ROOT = "/home/django/share/"
DEFAULT_TASK_NAME = "vineyard-semantic-seed-m3m-202603-202605-202607-v1"
DEFAULT_FLIGHTS = (
    "IHV_UPLOAD/_unsorted/M3M/DJI_202603031411_002",
    "IHV_UPLOAD/_unsorted/M3M/DJI_202605271529_007",
    "IHV_UPLOAD/_unsorted/M3M/DJI_202607151133_004",
)


def command_output(command: list[str]) -> str:
    """Run an operator command and return its text output.

    Args:
        command: Executable and arguments to run without a shell.

    Returns:
        Standard output produced by the command.

    Raises:
        subprocess.CalledProcessError: If the command exits unsuccessfully.
    """
    return subprocess.run(command, check=True, text=True, capture_output=True).stdout


def select_evenly(items: list[str], limit: int) -> list[str]:
    """Choose stable, uniformly spaced members without duplicating endpoints.

    Args:
        items: Ordered source paths to sample.
        limit: Maximum number of paths to return.

    Returns:
        Every item when it fits the limit; otherwise evenly spaced endpoints and interior
        paths.

    Raises:
        ValueError: If ``limit`` is not positive.
    """
    if limit <= 0:
        raise ValueError("images per flight must be positive")
    if len(items) <= limit:
        return items
    if limit == 1:
        return [items[0]]
    return [items[index * (len(items) - 1) // (limit - 1)] for index in range(limit)]


def backend_pod(namespace: str) -> str:
    """Return the live CVAT backend Pod that exposes the read-only server share.

    Args:
        namespace: Kubernetes namespace containing the CVAT Helm release.

    Returns:
        Name of the selected CVAT backend Pod, or an empty string when none are returned.

    Raises:
        subprocess.CalledProcessError: If kubectl cannot list Pods.
    """
    return command_output(
        [
            "kubectl",
            "-n",
            namespace,
            "get",
            "pod",
            "-l",
            "app.kubernetes.io/instance=cvat,tier=backend,component=server",
            "-o",
            "jsonpath={.items[0].metadata.name}",
        ]
    ).strip()


def server_images(namespace: str, pod: str, flight: str, limit: int) -> list[str]:
    """Read one flight's RGB imagery through CVAT's immutable server share.

    Args:
        namespace: Kubernetes namespace containing CVAT.
        pod: Backend Pod mounting the source share.
        flight: Path relative to CVAT's server-file root.
        limit: Number of evenly selected RGB images to return.

    Returns:
        Server-file paths relative to CVAT's shared-data root.

    Raises:
        RuntimeError: If the flight contains no matching RGB images.
        subprocess.CalledProcessError: If kubectl cannot inspect the mounted source.
    """
    source = f"{CVAT_SHARE_ROOT}{flight}"
    output = command_output(
        [
            "kubectl",
            "-n",
            namespace,
            "exec",
            pod,
            "-c",
            "cvat-backend",
            "--",
            "find",
            source,
            "-maxdepth",
            "1",
            "-type",
            "f",
            "-name",
            "*_D*.JPG",
            "-print",
        ]
    )
    images = sorted(path for path in output.splitlines() if path.startswith(CVAT_SHARE_ROOT))
    selected = select_evenly(images, limit)
    if not selected:
        raise RuntimeError(f"no RGB M3M images found under {flight}")
    return [path.removeprefix(CVAT_SHARE_ROOT) for path in selected]


def task_by_name(cvat_cli: Path, task_name: str, environment: dict[str, str]) -> int | None:
    """Return a matching task ID, preventing accidental duplicate imports.

    Args:
        cvat_cli: Authenticated wrapper used to list tasks.
        task_name: Exact CVAT task name to find.
        environment: Environment supplied to the wrapper, including its organization selection.

    Returns:
        Existing task ID, or ``None`` when the name has not been imported yet.

    Raises:
        subprocess.CalledProcessError: If CVAT task listing fails.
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


def main() -> int:
    """Create or report the seed task.

    Returns:
        Zero after reporting an existing task, printing a dry-run summary, or submitting an
        import.

    Raises:
        RuntimeError: If no backend Pod is available or CVAT does not list an accepted task.
        subprocess.CalledProcessError: If kubectl or CVAT CLI commands fail.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--namespace", default="ihv-cenic")
    parser.add_argument("--task-name", default=DEFAULT_TASK_NAME)
    parser.add_argument("--images-per-flight", type=int, default=60)
    parser.add_argument("--organization", default="IHVCENIC")
    parser.add_argument("--dry-run", action="store_true")
    arguments = parser.parse_args()

    cvat_cli = REPO_ROOT / "yolo" / "scripts" / "cvat_cli.sh"
    labels = REPO_ROOT / "yolo" / "vineyard-semantic.cvat-labels.json"
    environment = os.environ | {"CVAT_ORGANIZATION": arguments.organization}
    existing = task_by_name(cvat_cli, arguments.task_name, environment)
    if existing is not None:
        print(f"CVAT seed task already exists: id={existing} name={arguments.task_name}")
        return 0

    pod = backend_pod(arguments.namespace)
    if not pod:
        raise RuntimeError("no CVAT backend server Pod found")
    images = [
        image
        for flight in DEFAULT_FLIGHTS
        for image in server_images(
            arguments.namespace, pod, flight, arguments.images_per_flight
        )
    ]
    if arguments.dry_run:
        print(json.dumps({"task": arguments.task_name, "images": len(images), "flights": 3}))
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
            str(arguments.images_per_flight),
            "--sorting-method",
            "predefined",
            "--use_cache",
            arguments.task_name,
            "share",
            *images,
        ],
        check=True,
        env=environment,
    )
    created = task_by_name(cvat_cli, arguments.task_name, environment)
    if created is None:
        raise RuntimeError("CVAT accepted the import but the new task was not listed")
    print(
        f"created CVAT seed task: id={created} name={arguments.task_name} images={len(images)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
