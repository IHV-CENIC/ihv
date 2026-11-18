#!/usr/bin/env python3
"""Create one idempotent CVAT semantic seed-label task from sorted S3 imagery.

The creator lists rectilinear RGB images in the verified sorted flights, samples each
flight evenly, and delegates task creation to the authenticated CLI wrapper. It never
duplicates a task with the configured name. Add another verified flight with --flight.

Examples:
    $ python3 -m yolo.scripts.create_vineyard_semantic_seed_task --dry-run
    {"task": "vineyard-semantic-seed-m3m-sorted-202603-202607-v2", "images": 120, "flights": 2}
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import subprocess
from pathlib import Path

import boto3

from yolo.scripts import cvat_seed_task_client as _cvat


REPO_ROOT = Path(__file__).resolve().parents[2]
SORTED_ROOT = "IHV/SORTED/"
DEFAULT_TASK_NAME = "vineyard-semantic-seed-m3m-sorted-202603-202607-v2"
DEFAULT_FLIGHTS = (
    "IHV/SORTED/BLOCKS/G/2026-03-03/m3m/DJI_202603031411_002",
    "IHV/SORTED/BLOCKS/F/2026-07-15/m3m/DJI_202607151133_004",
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


def s3_client(namespace: str, secret_name: str, endpoint_url: str):
    """Read the namespace S3 Secret and return a client for listing source images."""
    encoded = json.loads(
        command_output(
            ["kubectl", "-n", namespace, "get", "secret", secret_name, "-o", "json"]
        )
    )["data"]
    credentials = {
        name: base64.b64decode(encoded[name]).decode()
        for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY")
    }
    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=credentials["AWS_ACCESS_KEY_ID"],
        aws_secret_access_key=credentials["AWS_SECRET_ACCESS_KEY"],
    )


def sorted_s3_images(client, bucket: str, flight: str, limit: int) -> list[str]:
    """List one sorted flight's RGB imagery for the CVAT sorted cloud storage.

    Args:
        client: Authenticated S3 client.
        bucket: Source S3 bucket.
        flight: S3 key prefix below IHV/SORTED.
        limit: Number of evenly selected RGB images to return.

    Returns:
        Source paths relative to the sorted CVAT cloud-storage prefix.

    Raises:
        RuntimeError: If the flight contains no matching RGB images.
        ValueError: If the flight is outside the sorted source root.
    """
    if not flight.startswith(SORTED_ROOT) or ".." in Path(flight).parts:
        raise ValueError(f"flight must be below {SORTED_ROOT}: {flight}")
    prefix = f"{flight.strip('/')}/"
    images = sorted(
        obj["Key"]
        for page in client.get_paginator("list_objects_v2").paginate(
            Bucket=bucket, Prefix=prefix
        )
        for obj in page.get("Contents", [])
        if obj["Key"].removeprefix(prefix).count("/") == 0
        and obj["Key"].endswith(".JPG")
        and "_D" in obj["Key"].removeprefix(prefix)
    )
    selected = select_evenly(images, limit)
    if not selected:
        raise RuntimeError(f"no RGB M3M images found under {flight}")
    # CVAT server_files are bucket keys, including the storage's configured prefix.
    return selected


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
    parser.add_argument(
        "--flight",
        action="append",
        dest="flights",
        help="Sorted S3 flight prefix; repeat to replace the defaults",
    )
    parser.add_argument("--images-per-flight", type=int, default=60)
    parser.add_argument("--cloud-storage-id", type=int, default=3)
    parser.add_argument("--s3-bucket", default="ihv-cenic")
    parser.add_argument("--s3-secret", default="s3-credentials")
    parser.add_argument("--s3-endpoint-url", default="https://s3-west.nrp-nautilus.io")
    parser.add_argument("--organization", default="IHVCENIC")
    parser.add_argument("--dry-run", action="store_true")
    arguments = parser.parse_args()
    flights = tuple(arguments.flights or DEFAULT_FLIGHTS)
    if arguments.cloud_storage_id <= 0:
        raise ValueError("cloud storage ID must be positive")

    cvat_cli = REPO_ROOT / "yolo" / "scripts" / "cvat_cli.sh"
    labels = REPO_ROOT / "yolo/config/vineyard-semantic.cvat-labels.json"
    environment = os.environ | {"CVAT_ORGANIZATION": arguments.organization}

    def load_images() -> list[str]:
        """List sorted M3M images only when the named task is absent."""
        client = s3_client(arguments.namespace, arguments.s3_secret, arguments.s3_endpoint_url)
        return [
            image
            for flight in flights
            for image in sorted_s3_images(
                client, arguments.s3_bucket, flight, arguments.images_per_flight
            )
        ]

    return _cvat.run_image_task_cli(
        _cvat.CvatImageTaskRequest(
            cvat_cli=cvat_cli,
            labels=labels,
            task_name=arguments.task_name,
            source="remote",
            load_images=load_images,
            segment_size=arguments.images_per_flight,
            environment=environment,
            cloud_storage_id=arguments.cloud_storage_id,
        ),
        _cvat.CvatImageTaskPresentation(
            existing_label="CVAT seed task already exists",
            created_label="created CVAT seed task",
            dry_run_payload=lambda images: {
                "task": arguments.task_name,
                "images": len(images),
                "flights": len(flights),
                "cloud_storage_id": arguments.cloud_storage_id,
            },
        ),
        dry_run=arguments.dry_run,
    )


if __name__ == "__main__":
    raise SystemExit(main())
