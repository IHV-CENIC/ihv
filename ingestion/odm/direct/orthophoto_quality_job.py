"""Render the Kubernetes Job that reviews one finished orthophoto.

The direct-ODM publication owner submits this Job each time a COG Job succeeds, when its run
Pod has ``MAP_ORTHOPHOTO_REVIEW_IMAGE``. The run launcher in
``ingestion/deploy/dagster/k8s/dagster.yaml`` sets that variable to its own ``job_image``, so
the review runs the code of the run that submits it. The review only reports, so publication
never waits for it. A map whose review was not submitted gets one from
``orthophoto_quality_backfill``.

The Job runs ``orthophoto_quality_review`` in the map Dagster image, which carries Rasterio and
NumPy. It reads each map from S3 or HTTPS, or from the direct-ODM scratch claim, which it
mounts read-only at ``/west``. It reads the block outlines and the reference maps from PostGIS
as the Dagster runtime role, and writes the JSON result to S3, beside the map by default. It
requests 1 CPU and 2 GiB, so NRP does not count it as an under-used Pod.

To review a map outside a batch, such as a rerun on the scratch claim, render the Job::

    python -m ingestion.odm.direct.orthophoto_quality_job --dataset-id ID
        --orthophoto SOURCE --out FOLDER [--capture-date YYYY-MM-DD --modality NAME]
        [--output S3_URI] [--image REF]

The command writes ``FOLDER/job.json``. Without ``--image`` it takes the ``job_image`` of the
Dagster manifest at ``HEAD``. Send the Job with ``kubectl create -f FOLDER/job.json``, and
follow it with ``python -m k8s.jobs.follow_job``.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import json
from pathlib import Path
import re
import subprocess
from typing import Any

from common.s3.uri import is_s3_uri
from ingestion.kubernetes.kubernetes_job_identity import (
    bounded_kubernetes_job_name,
    kubernetes_stage_labels,
)
from ingestion.kubernetes.kubernetes_job_manifest import (
    build_kubernetes_job_manifest,
    kubernetes_job_resources,
)
from ingestion.odm.direct.batch_job_support import (
    DIRECT_ODM_JOB_NAMESPACE,
    direct_odm_scratch_workspace_volume,
    place_direct_odm_job,
)
from ingestion.odm.direct.orthophoto_quality_catalog import quality_review_location

ORTHOPHOTO_REVIEW_IMAGE_ENV = "MAP_ORTHOPHOTO_REVIEW_IMAGE"
SCRATCH_MOUNT = "/west"
REVIEW_MODULE = "ingestion.odm.direct.orthophoto_quality_review"
REVIEW_STAGE = "orthophoto-quality"
REVIEW_APPLICATION = "map-direct-odm-batch"
_DEADLINE_SECONDS = 7200
_REPOSITORY = Path(__file__).resolve().parents[3]
_DAGSTER_MANIFEST = "ingestion/deploy/dagster/k8s/dagster.yaml"
_JOB_IMAGE = re.compile(r"^\s*job_image:\s*(\S+)\s*$", re.M)


def _on_scratch(source: str) -> bool:
    """Return whether a source is on the scratch claim, and refuse other local paths."""

    if is_s3_uri(source) or source.startswith("https://"):
        return False
    if source.startswith(SCRATCH_MOUNT + "/"):
        return True
    raise ValueError(f"the review Job reads S3, HTTPS, or {SCRATCH_MOUNT}/, not {source}")


def build_orthophoto_quality_job(
    *,
    dataset_id: str,
    orthophoto: str,
    image: str,
    batch_id: str,
    capture_date: str | None = None,
    modality: str | None = None,
    output: str | None = None,
) -> dict[str, Any]:
    """Build the Job that reviews one orthophoto against the reference maps of its blocks.

    Args:
        dataset_id: Catalog dataset of the map, for the lookup, the Job name, and the labels.
        orthophoto: S3 URI, HTTPS URL, or scratch-claim path of the reviewed map.
        image: Map Dagster image that carries the review code.
        batch_id: Batch that submits the Job, or a name for a manual review.
        capture_date: UTC capture date of the map. With ``modality`` it turns on the
            reference lookup.
        modality: Catalog modality of the map, such as ``rgb`` or ``multispectral``.
        output: S3 URI of the JSON result. The default is beside an S3 orthophoto.

    Returns:
        A placed ``batch/v1`` Job. The name changes with the batch and the map.

    Raises:
        ValueError: If the map is a local path outside the scratch claim, or the result
            would not go to S3.
    """

    location = output or quality_review_location(orthophoto)
    if not is_s3_uri(location):
        raise ValueError(f"the review result must go to S3, not {location}")
    scratch = _on_scratch(orthophoto)
    arguments = ["--orthophoto", orthophoto, "--output", location]
    if capture_date and modality:
        arguments += [
            "--dataset-id",
            dataset_id,
            "--capture-date",
            capture_date,
            "--modality",
            modality,
        ]
    container: dict[str, Any] = {
        "name": "review",
        "image": image,
        "command": ["python", "-m", REVIEW_MODULE],
        "args": arguments,
        "envFrom": [
            {"secretRef": {"name": "s3-credentials"}},
            {"secretRef": {"name": "map-dagster-runtime-credentials"}},
        ],
        "env": [
            {"name": "AWS_DEFAULT_REGION", "value": "us-west-2"},
            {"name": "POSTGRES_HOST", "value": "map-postgis"},
            {"name": "PGCONNECT_TIMEOUT", "value": "5"},
        ],
        "resources": kubernetes_job_resources(
            cpu="1", memory="2Gi", ephemeral_request="1Gi", ephemeral_limit="2Gi"
        ),
    }
    volumes = []
    if scratch:
        # The volume matches the workspace stages, so the placement requires us-west.
        container["volumeMounts"] = [
            {"name": "workspace", "mountPath": SCRATCH_MOUNT, "readOnly": True}
        ]
        volumes.append(direct_odm_scratch_workspace_volume())
    name = bounded_kubernetes_job_name(
        "map-quality", dataset_id, hash_value=f"{batch_id}\n{orthophoto}"
    )
    job = build_kubernetes_job_manifest(
        name=name,
        namespace=DIRECT_ODM_JOB_NAMESPACE,
        labels=kubernetes_stage_labels(REVIEW_APPLICATION, batch_id, dataset_id, REVIEW_STAGE),
        active_deadline_seconds=_DEADLINE_SECONDS,
        containers=[container],
        volumes=volumes,
        include_linux_node_selector=False,
    )
    return place_direct_odm_job(job)


def submission_failure_reason(error: Exception) -> str:
    """Return a short reason for a failed submission, with the API message if any."""

    message = str(error)
    body = getattr(error, "body", None)
    if body:
        try:
            message = str(json.loads(body).get("message") or message)
        except (AttributeError, TypeError, ValueError):
            pass
    status = getattr(error, "status", None)
    code = f" {status}" if status else ""
    return f"{type(error).__name__}{code}: {message}"[:300]


def committed_dagster_image(repository: Path = _REPOSITORY) -> str:
    """Return the run launcher ``job_image`` of the Dagster manifest at ``HEAD``.

    Raises:
        ValueError: If the manifest names no ``job_image``, or more than one.
    """

    text = subprocess.run(
        ["git", "-C", str(repository), "show", f"HEAD:{_DAGSTER_MANIFEST}"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    images = sorted(set(_JOB_IMAGE.findall(text)))
    if len(images) != 1:
        raise ValueError(
            f"{_DAGSTER_MANIFEST} must name one job_image. It names {len(images)}."
        )
    return images[0]


def main(argv: Sequence[str] | None = None) -> int:
    """Render one review Job into ``FOLDER/job.json`` and print its name."""

    parser = argparse.ArgumentParser(description="Render the review Job of one orthophoto.")
    parser.add_argument("--dataset-id", required=True)
    parser.add_argument("--orthophoto", required=True)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--capture-date")
    parser.add_argument("--modality")
    parser.add_argument("--output")
    parser.add_argument("--image")
    parser.add_argument("--batch-id", default="manual-review")
    args = parser.parse_args(argv)
    job = build_orthophoto_quality_job(
        dataset_id=args.dataset_id,
        orthophoto=args.orthophoto,
        image=args.image or committed_dagster_image(),
        batch_id=args.batch_id,
        capture_date=args.capture_date,
        modality=args.modality,
        output=args.output,
    )
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / "job.json").open("x", encoding="utf-8") as handle:
        json.dump(job, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(job["metadata"]["name"])
    return 0


__all__ = [
    "ORTHOPHOTO_REVIEW_IMAGE_ENV",
    "REVIEW_APPLICATION",
    "REVIEW_MODULE",
    "REVIEW_STAGE",
    "SCRATCH_MOUNT",
    "build_orthophoto_quality_job",
    "committed_dagster_image",
    "main",
    "submission_failure_reason",
]


if __name__ == "__main__":
    raise SystemExit(main())
