"""Submit review Jobs for the published orthophotos that have no review result.

The Dagster job ``map_orthophoto_review_backfill_job`` runs one pass each hour through
``backfill_pass``. The command is our recovery fallback. Run it where the live catalog, S3,
and Job creation all work, as in a map Dagster run Pod::

    python -m ingestion.odm.direct.orthophoto_quality_backfill [--limit 4] [--follow]
        [--poll-seconds 60] [--image REF] [--batch-id backfill] [--dry-run]

Each pass lists the published orthophotos of the catalog and reads the review result beside
each COG. A map without a result is pending. That includes each map whose review the batch
marked ``not_submitted``. The pass counts the active review Jobs, and it submits pending maps
until ``--limit`` Jobs are active. A map that has an active review Job waits for it. Each Job
requests 1 CPU and 2 GiB, so NRP does not count it as an under-used Pod.

With ``--follow`` the command repeats each ``--poll-seconds`` until no map is pending and no
review Job is active. It submits each map once in a run, so a review that ends without a
result does not loop. A refused create is tried again in the next pass. ``--image`` defaults
to ``MAP_ORTHOPHOTO_REVIEW_IMAGE``. Each pass prints one JSON line.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Mapping, Sequence
import json
import os
import time
from typing import Any

from ingestion.catalog.live.catalog import LiveCatalogStore
from ingestion.kubernetes.kubernetes_job_identity import kubernetes_slug
from ingestion.odm.direct.batch_job_support import DIRECT_ODM_JOB_NAMESPACE
from ingestion.odm.direct.batch_kubernetes import batch_api as _batch_api
from ingestion.odm.direct.orthophoto_quality_catalog import (
    CatalogMap,
    published_orthophotos,
    read_review,
)
from ingestion.odm.direct.orthophoto_quality_job import (
    ORTHOPHOTO_REVIEW_IMAGE_ENV,
    REVIEW_APPLICATION,
    REVIEW_STAGE,
    build_orthophoto_quality_job,
    submission_failure_reason,
)
from ingestion.storage.s3_clients import MEDIA_READ_PROFILE, s3_client

DEFAULT_LIMIT = 4
_SELECTOR = f"app.kubernetes.io/name={REVIEW_APPLICATION},ihv.cenic/stage={REVIEW_STAGE}"


def _field(value: Any, name: str, default: Any = None) -> Any:
    """Read a field of a Kubernetes client object or of its dictionary form."""

    if isinstance(value, Mapping):
        return value.get(name, default)
    return getattr(value, name, default)


def active_review_datasets(batch_api: Any) -> set[str]:
    """Return the dataset labels of the review Jobs that have not finished."""

    active: set[str] = set()
    token = None
    while True:
        response = batch_api.list_namespaced_job(
            namespace=DIRECT_ODM_JOB_NAMESPACE,
            label_selector=_SELECTOR,
            limit=100,
            _continue=token,
            _request_timeout=(3, 20),
        )
        for job in _field(response, "items", []) or []:
            conditions = _field(_field(job, "status"), "conditions", []) or []
            if not any(
                _field(c, "type") in {"Complete", "Failed"} and _field(c, "status") == "True"
                for c in conditions
            ):
                labels = _field(_field(job, "metadata"), "labels", {}) or {}
                active.add(str(labels.get("ihv.cenic/dataset", "")))
        metadata = _field(response, "metadata")
        token = _field(metadata, "_continue") or _field(metadata, "continue") or None
        if not token:
            return active


def run_pass(
    *,
    maps: Sequence[CatalogMap],
    review_of: Callable[[str], Mapping[str, Any] | None],
    batch_api: Any,
    image: str,
    batch_id: str,
    limit: int,
    attempted: set[str],
    dry_run: bool = False,
) -> dict[str, Any]:
    """Submit the next pending maps up to ``limit`` active Jobs, and summarize the pass.

    Args:
        maps: Published orthophotos, newest first.
        review_of: Reads the review result of a map, or None when it has none.
        batch_api: Kubernetes BatchV1 API client.
        image: Map Dagster image that carries the review code.
        batch_id: Batch name of the Jobs. The Job name of a map changes only with it.
        limit: Most review Jobs active at once.
        attempted: Datasets submitted earlier in this run. The pass adds its own.
        dry_run: List what the pass would submit, and create nothing.

    Returns:
        Counts of the maps by review status, the pending and active counts, and the datasets
        submitted, found existing, or refused.
    """

    counts = {"published": len(maps), "clean": 0, "flagged": 0, "error": 0, "unreadable": 0}
    missing: list[CatalogMap] = []
    for found in maps:
        try:
            review = review_of(found.orthophoto)
        except Exception:  # One unreadable result must not stop the pass.
            counts["unreadable"] += 1
            continue
        if review is None:
            missing.append(found)
        else:
            status = str(review.get("status"))
            counts[status if status in counts else "error"] += 1
    active = active_review_datasets(batch_api)
    pending = [
        found
        for found in missing
        if kubernetes_slug(found.dataset_id)[:63] not in active
        and found.dataset_id not in attempted
    ]
    summary: dict[str, Any] = {
        **counts,
        "pending": len(pending),
        "active": len(active),
        "submitted": [],
        "existing": [],
        "refused": [],
    }
    for found in pending[: max(0, limit - len(active))]:
        job = build_orthophoto_quality_job(
            dataset_id=found.dataset_id,
            orthophoto=found.orthophoto,
            image=image,
            batch_id=batch_id,
            capture_date=found.capture_date,
            modality=found.modality,
        )
        if dry_run:
            summary["submitted"].append(found.dataset_id)
            continue
        try:
            batch_api.create_namespaced_job(namespace=DIRECT_ODM_JOB_NAMESPACE, body=job)
        except Exception as error:
            if getattr(error, "status", None) == 409:
                summary["existing"].append(found.dataset_id)
                attempted.add(found.dataset_id)
            else:
                reason = submission_failure_reason(error)
                summary["refused"].append({"dataset_id": found.dataset_id, "reason": reason})
            continue
        summary["submitted"].append(found.dataset_id)
        attempted.add(found.dataset_id)
    return summary


def _published_maps() -> list[CatalogMap]:
    """Read the published orthophotos from the live catalog."""

    store = LiveCatalogStore.from_env()
    try:
        with store.connection.cursor() as cursor:
            maps = published_orthophotos(cursor, store.schema)
        store.connection.rollback()
        return maps
    finally:
        store.close()


def backfill_pass(
    *,
    image: str,
    limit: int = DEFAULT_LIMIT,
    dry_run: bool = False,
    batch_id: str = "backfill",
    attempted: set[str] | None = None,
    batch_api: Any = None,
    client: Any = None,
) -> dict[str, Any]:
    """Run one pass against the live catalog, S3, and the Kubernetes API.

    Args:
        image: Map Dagster image that carries the review code.
        limit: Most review Jobs active at once.
        dry_run: List what the pass would submit, and create nothing.
        batch_id: Batch name of the Jobs.
        attempted: Datasets submitted earlier in the same run, for ``--follow``.
        batch_api: Kubernetes BatchV1 API client. The default loads the cluster config.
        client: S3 client for the review results. The default reads the environment.

    Returns:
        The summary of ``run_pass``.
    """

    s3 = client or s3_client(MEDIA_READ_PROFILE)
    return run_pass(
        maps=_published_maps(),
        review_of=lambda orthophoto: read_review(orthophoto, s3),
        batch_api=batch_api or _batch_api(),
        image=image,
        batch_id=batch_id,
        limit=limit,
        attempted=set() if attempted is None else attempted,
        dry_run=dry_run,
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Run one backfill pass, or repeat passes with ``--follow`` until all maps are done."""

    parser = argparse.ArgumentParser(description="Review published maps without a review.")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
    parser.add_argument("--follow", action="store_true")
    parser.add_argument("--poll-seconds", type=float, default=60.0)
    parser.add_argument("--image", default=os.environ.get(ORTHOPHOTO_REVIEW_IMAGE_ENV, ""))
    parser.add_argument("--batch-id", default="backfill")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if not args.image.strip():
        parser.error(f"give --image or set {ORTHOPHOTO_REVIEW_IMAGE_ENV}")
    if args.limit < 1:
        parser.error("--limit must be at least 1")
    api = _batch_api()
    client = s3_client(MEDIA_READ_PROFILE)
    attempted: set[str] = set()
    while True:
        summary = backfill_pass(
            image=args.image.strip(),
            limit=args.limit,
            dry_run=args.dry_run,
            batch_id=args.batch_id,
            attempted=attempted,
            batch_api=api,
            client=client,
        )
        print(json.dumps(summary, sort_keys=True), flush=True)
        if not args.follow or args.dry_run or not (summary["pending"] or summary["active"]):
            return 0
        time.sleep(args.poll_seconds)


__all__ = ["DEFAULT_LIMIT", "active_review_datasets", "backfill_pass", "main", "run_pass"]


if __name__ == "__main__":
    raise SystemExit(main())
