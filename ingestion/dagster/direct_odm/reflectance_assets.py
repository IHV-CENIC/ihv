"""Declare the Dagster assets that scale published maps to reflectance and check the result.

``map_reflectance_scale_job`` materializes ``map_reflectance_scale``. It runs
:func:`ingestion.odm.direct.reflectance_scale_batch.scale_maps` on the maps of
``dataset_ids``, on each listed published multispectral map without factors when
``all_single_flight`` is true, or on each map that the post-ODM scale calibrated when
``all_scaled`` is true. The last choice scales a map again where the survey gives it other
factors now, and leaves the other maps ``scaled``. ``dry_run`` defaults to true, so a run
writes nothing until we set it to false. Each map gets its state in the run metadata. A refused
map, such as a map of several flights, is listed with its reason. The run fails when a Job or a
registration fails, or when a scaled COG has no receipt.

``map_reflectance_verify_job`` materializes ``map_reflectance_verify``. It runs the rows check
on the scaled maps of ``dataset_ids``, or on every scaled map when ``all_scaled`` is true, the
seams check on each pair of ``seam_pairs``, and the leave-one-out check of the survey medians.
It reads sample windows of the maps, 4 maps at a time, so it runs in the run Pod. The run fails
when a check flags a map or cannot read it.

Both runs ask for 1 CPU, as they mostly wait on the catalog, S3, and Jobs. The scale run asks
for 2 GiB. The verify run asks for 4 GiB, for the windows of 4 maps at once.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping, Sequence
from typing import Any

from ingestion.dagster.config.schema import (
    config_schema_from_defaults as _config_schema_from_defaults,
)
from ingestion.dagster.config.schema import (
    runtime_config_from_defaults as _runtime_config_from_defaults,
)
from ingestion.odm.direct.orthophoto_quality_job import ORTHOPHOTO_REVIEW_IMAGE_ENV

from dagster import (  # type: ignore[import-not-found]
    Array,
    Bool,
    Failure,
    Int,
    MetadataValue,
    Output,
    String,
    asset,
)

REFLECTANCE_GROUP = "reflectance_calibration"


def _run_k8s_tags(memory: str, memory_limit: str) -> dict[str, str]:
    """Return the run tags of a run Pod with 1 CPU and the given memory."""

    resources = {
        "requests": {"cpu": "1", "memory": memory},
        "limits": {"cpu": "1200m", "memory": memory_limit},
    }
    return {
        "dagster-k8s/config": json.dumps(
            {"container_config": {"resources": resources}}, sort_keys=True
        )
    }


REFLECTANCE_SCALE_RUN_K8S_TAGS = _run_k8s_tags("2Gi", "3Gi")
REFLECTANCE_VERIFY_RUN_K8S_TAGS = _run_k8s_tags("4Gi", "4608Mi")
REFLECTANCE_SCALE_DEFAULTS: dict[str, Any] = {
    "dataset_ids": [],
    "all_single_flight": False,
    "all_scaled": False,
    "limit": 4,
    "dry_run": True,
    # The run launcher sets this variable to its own job_image, the map Dagster image.
    "image": os.environ.get(ORTHOPHOTO_REVIEW_IMAGE_ENV, ""),
    "poll_seconds": 60,
    "max_wait_minutes": 600,
}
REFLECTANCE_VERIFY_DEFAULTS: dict[str, Any] = {
    "dataset_ids": [],
    "all_scaled": False,
    "seam_pairs": [],
    "loo": True,
}


def _runtime() -> Any:
    """Return the catalog and S3 runtime of the scale command."""

    from ingestion.odm.direct.reflectance_scale import LiveRuntime

    return LiveRuntime()


def _batch_api() -> Any:
    """Return the Kubernetes BatchV1 client of the run Pod."""

    from ingestion.odm.direct.batch_kubernetes import batch_api

    return batch_api()


def _query(runtime: Any, query: Any) -> list[str]:
    """Run one dataset query of the scale batch on the catalog of a runtime."""

    with runtime.store.connection.cursor() as cursor:
        found = query(cursor, runtime.store.schema)
    runtime.store.connection.rollback()
    return list(found)


def _table(rows: Sequence[Mapping[str, Any]], columns: Sequence[str]) -> str:
    """Return a Markdown table of some fields of each row."""

    lines = ["| " + " | ".join(columns) + " |", "|" + " --- |" * len(columns)]
    for row in rows:
        cells = [str(row.get(column, "")).replace("|", "/") for column in columns]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _chosen_ids(
    config: Mapping[str, Any], every: Sequence[str]
) -> tuple[list[str], str | None]:
    """Return the configured datasets, or the one key of ``every`` that the config sets.

    Raises:
        Failure: Unless the config gives datasets or sets one key of ``every``, and no more.
    """

    ids = [str(value).strip() for value in config["dataset_ids"] if str(value).strip()]
    chosen = [key for key in every if config[key]]
    if len(chosen) + bool(ids) != 1:
        raise Failure(
            f"give dataset_ids or set one of {', '.join(every)}, and no more than one of them"
        )
    return ids, (chosen[0] if chosen else None)


@asset(
    group_name=REFLECTANCE_GROUP,
    description=(
        "Scale published single-flight multispectral maps to reflectance with their panel "
        "factors. Each new COG goes beside the old one, and the catalog and STAC record the "
        "factors. A map of several flights is refused and listed."
    ),
    config_schema=_config_schema_from_defaults(
        REFLECTANCE_SCALE_DEFAULTS,
        {
            "dataset_ids": Array(String),
            "all_single_flight": Bool,
            "all_scaled": Bool,
            "limit": Int,
            "dry_run": Bool,
            "image": String,
            "poll_seconds": Int,
            "max_wait_minutes": Int,
        },
    ),
)
def map_reflectance_scale(context) -> Any:
    """Scale and register the chosen maps, and report the state of each map.

    Args:
        context: Dagster execution context with the run config.

    Yields:
        The result of each map, with its counts and tables as metadata.

    Raises:
        Failure: If the config is not valid, or a Job or a registration failed.
    """

    from ingestion.odm.direct import reflectance_scale_batch as batch

    config = _runtime_config_from_defaults(
        REFLECTANCE_SCALE_DEFAULTS, context.op_execution_context.op_config
    )
    ids, every = _chosen_ids(config, ("all_single_flight", "all_scaled"))
    image = str(config["image"]).strip()
    if not config["dry_run"] and not image:
        raise Failure(f"give image or set {ORTHOPHOTO_REVIEW_IMAGE_ENV} to write")
    if int(config["limit"]) < 1:
        raise Failure("limit must be at least 1")
    runtime = _runtime()
    try:
        queries = {
            "all_single_flight": batch.single_flight_candidates,
            "all_scaled": batch.scaled_maps,
        }
        dataset_ids = ids or _query(runtime, queries[str(every)])
        summary = batch.scale_maps(
            runtime,
            None if config["dry_run"] else _batch_api(),
            dataset_ids,
            batch.ScaleSettings(
                image=image,
                batch_id=f"dagster-{context.run.run_id[:8]}",
                limit=int(config["limit"]),
                dry_run=bool(config["dry_run"]),
                poll_seconds=float(config["poll_seconds"]),
                max_wait_seconds=60.0 * float(config["max_wait_minutes"]),
            ),
        )
    finally:
        runtime.close()
    maps = summary["maps"]
    refused = [found for found in maps if found["status"] == "refused"]
    metadata = {
        "dry_run": MetadataValue.bool(bool(config["dry_run"])),
        "counts": MetadataValue.json(summary["counts"]),
        "maps": MetadataValue.md(
            _table(maps, ("dataset_id", "status", "method", "match", "factors", "job"))
        ),
        "refused": MetadataValue.md(_table(refused, ("dataset_id", "reason", "detail"))),
        "results": MetadataValue.json(maps),
    }
    failed = [found for found in maps if found["status"] in batch.FAILED_STATES]
    if failed:
        raise Failure(
            f"{len(failed)} maps did not scale: "
            + ", ".join(f"{found['dataset_id']} {found['status']}" for found in failed),
            metadata=metadata,
        )
    yield Output(summary, metadata=metadata)


@asset(
    group_name=REFLECTANCE_GROUP,
    description=(
        "Check scaled multispectral maps over the vine rows of each block, the seams of "
        "neighbouring flights, and the survey medians by leave-one-out."
    ),
    config_schema=_config_schema_from_defaults(
        REFLECTANCE_VERIFY_DEFAULTS,
        {
            "dataset_ids": Array(String),
            "all_scaled": Bool,
            "seam_pairs": Array(Array(String)),
            "loo": Bool,
        },
    ),
)
def map_reflectance_verify(context) -> Any:
    """Run the reflectance checks and report each result.

    Args:
        context: Dagster execution context with the run config.

    Yields:
        The results, with the status of each check as metadata.

    Raises:
        Failure: If the config is not valid, or a check flags a map or cannot read it.
    """

    from ingestion.odm.direct import reflectance_scale_batch as batch
    from ingestion.odm.direct.reflectance_verify import verify

    config = _runtime_config_from_defaults(
        REFLECTANCE_VERIFY_DEFAULTS, context.op_execution_context.op_config
    )
    pairs = [list(pair) for pair in config["seam_pairs"]]
    if any(len(pair) != 2 for pair in pairs):
        raise Failure("each seam pair names two datasets")
    ids = [str(value).strip() for value in config["dataset_ids"] if str(value).strip()]
    if ids and config["all_scaled"]:
        raise Failure("give dataset_ids or set all_scaled, not both")
    runtime = _runtime()
    try:
        if config["all_scaled"]:
            ids = _query(runtime, batch.scaled_maps)
        result = verify(runtime, dataset_ids=ids, seam_pairs=pairs, loo=bool(config["loo"]))
    finally:
        runtime.close()
    checks = result["checks"]
    metadata = {
        "counts": MetadataValue.json(result["counts"]),
        "checks": MetadataValue.md(
            _table(checks, ("check", "dataset_id", "dataset_ids", "status", "flagged_blocks"))
        ),
        "results": MetadataValue.json(result),
    }
    bad = [check for check in checks if check["status"] in {"flag", "error"}]
    if bad:
        raise Failure(f"{len(bad)} checks flagged or failed", metadata=metadata)
    yield Output(result, metadata=metadata)


REFLECTANCE_ASSETS = (map_reflectance_scale, map_reflectance_verify)

__all__ = [
    "REFLECTANCE_ASSETS",
    "REFLECTANCE_SCALE_RUN_K8S_TAGS",
    "REFLECTANCE_VERIFY_RUN_K8S_TAGS",
    "map_reflectance_scale",
    "map_reflectance_verify",
]
