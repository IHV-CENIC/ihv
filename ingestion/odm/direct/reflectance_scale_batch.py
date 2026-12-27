"""Scale published single-flight multispectral maps to reflectance from a Dagster run.

``map_reflectance_scale_job`` runs :func:`scale_maps`. For each map it reads the catalog record
and the scale plan of :mod:`ingestion.odm.direct.reflectance_scale`, and puts the map in one
state:

- ``scaled``: the record has the factors that the survey gives it. Nothing changes.
- ``calibrated``: ODM gave each photo the factor that the survey gives it now, as the factor
  file of the ODM output shows, or its flights took different factors in a band.
- ``refused``: the plan refuses the map, such as a map of flights that take different factors,
  which needs a rerun.
- ``incomplete``: the scaled COG exists without its receipt. We never overwrite it, so the map
  waits for our review.
- the receipt exists: the run registers the map.
- else the run scales the map in a Kubernetes Job.

A map that this module scaled before, and that the survey now gives other factors, takes the
last two states. Its Job scales the old COG again into a free name slot, and its result names
the factors that it replaces. So does a map whose ODM run applied the medians of an earlier
survey. Its Job multiplies the published COG by the new medians over the old ones.

The Job runs ``reflectance_scale scale`` in the map Dagster image. It reads and writes
512-pixel windows, so it requests 2 CPU and 2 GiB. The run sizes its disk from the old COG, as
:func:`scratch_gib` explains. At most :data:`MAX_ACTIVE_JOBS` Jobs run at once, and one at a
time for the maps of one folder, as the Job of a map plans its name slot when it starts. The
run waits for each Job, then registers the new COG with its factors in the catalog and the STAC
item. A Job of an earlier run that is still active is followed, not submitted again. The Job
writes the new COG beside the old one and never sends an S3 delete.

``limit`` bounds the maps that one run scales. Maps over the limit are ``deferred``. With
``dry_run`` the run reads only, and reports ``would_scale`` and ``would_register``.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from ingestion.kubernetes.kubernetes_job_identity import (
    bounded_kubernetes_job_name,
    kubernetes_slug,
    kubernetes_stage_labels,
)
from ingestion.kubernetes.kubernetes_job_manifest import (
    build_kubernetes_job_manifest,
    kubernetes_job_resources,
)
from ingestion.odm.direct.batch_job_support import (
    DIRECT_ODM_JOB_NAMESPACE,
    catalog_job_environment,
    place_direct_odm_job,
)
from ingestion.odm.direct.batch_kubernetes import job_state, unfinished_jobs
from ingestion.odm.direct.orthophoto_quality_job import submission_failure_reason
from ingestion.odm.direct.reflectance_scale import METADATA_KEY, METHOD, MODALITY, ScaleRefusal

SCALE_APPLICATION = "map-reflectance-scale"
SCALE_STAGE = "reflectance-scale"
SCALE_MODULE = "ingestion.odm.direct.reflectance_scale"
SCRATCH_MOUNT = "/scratch"
MAX_ACTIVE_JOBS = 4
JOB_CPU = "2"
JOB_MEMORY = "2Gi"
# Enough GDAL cache that the Job uses over 20% of its memory, so NRP does not count it idle.
GDAL_CACHE_MB = 512
FAILED_STATES = ("submit_failed", "scale_failed", "register_failed", "incomplete")
_DEADLINE_SECONDS = 4 * 3600
_GIB = 1024**3
_SELECTOR = f"app.kubernetes.io/name={SCALE_APPLICATION},ihv.cenic/stage={SCALE_STAGE}"


class ScaleRuntime(Protocol):
    """The catalog and S3 reads and writes of the scale run."""

    def record(self, dataset_id: str) -> dict[str, Any]:
        """Return the catalog record of a dataset."""

    def plan(self, dataset_id: str) -> dict[str, Any]:
        """Return the scale plan of a dataset, or raise :class:`ScaleRefusal`."""

    def exists(self, bucket: str, key: str) -> bool:
        """Return whether an S3 object exists."""

    def size(self, bucket: str, key: str) -> int:
        """Return the byte count of an S3 object."""

    def register(self, dataset_id: str) -> dict[str, Any]:
        """Point the record of a scaled map at its new COG and record the factors."""


@dataclass(frozen=True)
class ScaleSettings:
    """The settings of one scale run.

    Attributes:
        image: Map Dagster image of the scale Jobs.
        batch_id: Name of the run in the Job names and labels.
        limit: Most maps that the run scales.
        dry_run: Read only, and report what the run would do.
        poll_seconds: Wait between two reads of the Job states.
        max_wait_seconds: Longest wait for the Jobs. Jobs still active then stay ``running``.
    """

    image: str
    batch_id: str
    limit: int
    dry_run: bool = True
    poll_seconds: float = 60.0
    max_wait_seconds: float = 10 * 3600.0


def single_flight_candidates(cursor: Any, schema: str) -> list[str]:
    """Return the listed published multispectral maps without factors, newest first.

    The plan of each map refuses the maps among them whose flights take different factors.
    """

    cursor.execute(
        f"""
        select d.dataset_id
        from {schema}.map_catalog_datasets d
        where d.asset_class = 'derived_raster'
          and d.processing_state = 'published'
          and d.modality = %(modality)s
          and d.storage_uri like 's3://%%.tif'
          and coalesce(d.record ->> 'stac_listed', 'true') <> 'false'
          and d.record #> '{{processing_metadata,{METADATA_KEY}}}' is null
        order by d.capture_start desc nulls last, d.dataset_id
        """,
        {"modality": MODALITY},
    )
    return [str(row[0]) for row in cursor.fetchall()]


def scaled_maps(cursor: Any, schema: str) -> list[str]:
    """Return the maps that the post-ODM scale calibrated, newest first."""

    cursor.execute(
        f"""
        select d.dataset_id
        from {schema}.map_catalog_datasets d
        where d.record #>> '{{processing_metadata,{METADATA_KEY},method}}' = '{METHOD}'
        order by d.capture_start desc nulls last, d.dataset_id
        """
    )
    return [str(row[0]) for row in cursor.fetchall()]


def scratch_gib(source_bytes: int) -> int:
    """Return the disk of a scale Job: three copies of the old COG and 2 GiB.

    The scale needs at most about 1.9 copies of the old COG at once: the intermediate GTiff,
    the temporary overviews, and the new COG, after the Job removes its copy of the old COG.
    The file system also reserves space past the end of a file that grows, and the size limit
    of the volume counts that space. On December 25 one map of 5.3 GiB used 16 GiB while the
    Job kept its copy of the old COG to the end, and maps of 5 to 16 GiB failed at that limit.
    """

    return math.ceil(3 * source_bytes / _GIB) + 2


def build_scale_job(
    *, dataset_id: str, source_key: str, source_bytes: int, image: str, batch_id: str
) -> dict[str, Any]:
    """Build the Job that scales one map and writes its receipt.

    Args:
        dataset_id: Catalog dataset of the map.
        source_key: S3 key of the old COG, for the Job name.
        source_bytes: Size of the old COG, for the disk of the Job.
        image: Map Dagster image that carries the scale code.
        batch_id: Run that submits the Job.

    Returns:
        A placed ``batch/v1`` Job. The name changes with the run and the map.
    """

    disk = scratch_gib(source_bytes)
    container = {
        "name": "scale",
        "image": image,
        "command": ["python", "-m", SCALE_MODULE],
        "args": ["scale", dataset_id, "--workdir", f"{SCRATCH_MOUNT}/work"],
        **catalog_job_environment({"name": "GDAL_CACHEMAX", "value": str(GDAL_CACHE_MB)}),
        "resources": kubernetes_job_resources(
            cpu=JOB_CPU,
            memory=JOB_MEMORY,
            ephemeral_request=f"{disk + 1}Gi",
            ephemeral_limit=f"{disk + 2}Gi",
        ),
        "volumeMounts": [{"name": "scratch", "mountPath": SCRATCH_MOUNT}],
    }
    job = build_kubernetes_job_manifest(
        name=bounded_kubernetes_job_name(
            "map-reflectance", dataset_id, hash_value=f"{batch_id}\n{source_key}"
        ),
        namespace=DIRECT_ODM_JOB_NAMESPACE,
        labels=kubernetes_stage_labels(SCALE_APPLICATION, batch_id, dataset_id, SCALE_STAGE),
        active_deadline_seconds=_DEADLINE_SECONDS,
        containers=[container],
        volumes=[{"name": "scratch", "emptyDir": {"sizeLimit": f"{disk}Gi"}}],
        include_linux_node_selector=False,
    )
    return place_direct_odm_job(job)


def _plan_fields(plan: Mapping[str, Any]) -> dict[str, Any]:
    """Return the fields of a plan that the run reports."""

    return {
        "factors": dict(plan["factors"]),
        "method": plan["method"],
        "match": plan["match"],
        "flight": plan["flight"],
        "storage_uri": plan["storage_uri"],
        "replaced_factors": (plan.get("replaces") or {}).get("factors"),
    }


def _register(runtime: ScaleRuntime, dataset_id: str, result: dict[str, Any]) -> None:
    """Register one scaled map and record the outcome in its result.

    A map that another run registered meanwhile stays ``scaled``.
    """

    try:
        saved = runtime.register(dataset_id)
    except ScaleRefusal as refusal:
        if refusal.code == "current":
            result.update(status="scaled")
        else:
            result.update(status="register_failed", detail=str(refusal))
        return
    except (ValueError, FileNotFoundError) as error:
        result.update(status="register_failed", detail=str(error))
        return
    result.update(status="registered", storage_uri=saved["storage_uri"])


def _sort(
    runtime: ScaleRuntime, dataset_id: str, result: dict[str, Any]
) -> tuple[str, dict[str, Any] | None]:
    """Set the state of one map from its record and plan, and return the next step for it.

    Returns:
        ``("scale", plan)``, ``("register", plan)``, or ``("", None)`` when the map has a
        final state.
    """

    try:
        record = runtime.record(dataset_id)
    except FileNotFoundError:
        result.update(status="refused", reason="not_in_catalog")
        return "", None
    try:
        plan = runtime.plan(dataset_id)
    except ScaleRefusal as refusal:
        if refusal.code == "current":
            calibration = (record.get("processing_metadata") or {}).get(METADATA_KEY) or {}
            result.update(
                status="scaled",
                storage_uri=record.get("storage_uri"),
                factors=calibration.get("factors"),
            )
        elif refusal.code == "calibrated":
            result.update(status="calibrated")
        else:
            result.update(status="refused", reason=refusal.code, detail=str(refusal))
        return "", None
    result.update(_plan_fields(plan))
    if runtime.exists(plan["bucket"], plan["receipt_key"]):
        return "register", plan
    if runtime.exists(plan["bucket"], plan["scaled_key"]):
        result.update(
            status="incomplete",
            detail="the scaled COG exists without its receipt, and we never overwrite it",
        )
        return "", None
    return "scale", plan


def _triage(
    runtime: ScaleRuntime, dataset_ids: Sequence[str], results: dict[str, dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[str]]:
    """Set the state of each map, and return the plans to scale and the maps to register."""

    to_scale: list[dict[str, Any]] = []
    to_register: list[str] = []
    for dataset_id in dict.fromkeys(dataset_ids):
        results[dataset_id] = {"dataset_id": dataset_id}
        step, plan = _sort(runtime, dataset_id, results[dataset_id])
        if step == "register":
            to_register.append(dataset_id)
        elif step == "scale" and plan is not None:
            to_scale.append(plan)
    return to_scale, to_register


def _folder(plan: Mapping[str, Any]) -> str:
    """Return the folder of the scaled COG of a plan."""

    return str(plan["scaled_key"]).rsplit("/", 1)[0]


def scale_maps(
    runtime: ScaleRuntime,
    batch_api: Any,
    dataset_ids: Sequence[str],
    settings: ScaleSettings,
    *,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> dict[str, Any]:
    """Scale and register the maps that need it, and return the result of each map.

    Args:
        runtime: Catalog and S3 access.
        batch_api: Kubernetes BatchV1 API client.
        dataset_ids: Maps to consider, in order.
        settings: Image, limit, dry run, and waits of the run.
        sleep: Waits between two reads of the Job states.
        clock: Monotonic clock of the wait limit.

    Returns:
        The count of the maps in each state, and the result of each map in order.
    """

    results: dict[str, dict[str, Any]] = {}
    to_scale, to_register = _triage(runtime, dataset_ids, results)
    for plan in to_scale[settings.limit :]:
        results[plan["dataset_id"]]["status"] = "deferred"
    to_scale = to_scale[: settings.limit]
    if settings.dry_run:
        for plan in to_scale:
            results[plan["dataset_id"]]["status"] = "would_scale"
        for dataset_id in to_register:
            results[dataset_id]["status"] = "would_register"
        return _summary(results)
    for dataset_id in to_register:
        _register(runtime, dataset_id, results[dataset_id])
    earlier = unfinished_jobs(batch_api, _SELECTOR)
    pending = list(to_scale)
    plans: dict[str, dict[str, Any]] = {}
    active: dict[str, str] = {}
    deadline = clock() + settings.max_wait_seconds
    while pending or active:
        while pending and len(active) < MAX_ACTIVE_JOBS:
            # The Job of a map plans its name slot when it starts. So one Job at a time scales
            # a map of a folder, and the run plans each map again before its Job, when the
            # receipt of the Job before it holds its slot.
            busy = {_folder(plans[dataset_id]) for dataset_id in active}
            index = next((i for i, p in enumerate(pending) if _folder(p) not in busy), None)
            if index is None:
                break
            dataset_id = pending.pop(index)["dataset_id"]
            step, fresh = _sort(runtime, dataset_id, results[dataset_id])
            if step == "register":
                _register(runtime, dataset_id, results[dataset_id])
            if step != "scale" or fresh is None:
                continue
            plans[dataset_id] = fresh
            name = earlier.get(kubernetes_slug(dataset_id)[:63])
            if name is None:
                job = build_scale_job(
                    dataset_id=dataset_id,
                    source_key=fresh["source_key"],
                    source_bytes=runtime.size(fresh["bucket"], fresh["source_key"]),
                    image=settings.image,
                    batch_id=settings.batch_id,
                )
                name = job["metadata"]["name"]
                try:
                    batch_api.create_namespaced_job(
                        namespace=DIRECT_ODM_JOB_NAMESPACE, body=job
                    )
                except Exception as error:  # One refused create must not stop the run.
                    if getattr(error, "status", None) != 409:
                        results[dataset_id].update(
                            status="submit_failed", detail=submission_failure_reason(error)
                        )
                        continue
            results[dataset_id]["job"] = name
            active[dataset_id] = name
        for dataset_id, name in list(active.items()):
            state = job_state(batch_api, name, namespace=DIRECT_ODM_JOB_NAMESPACE)
            if state == "running":
                continue
            del active[dataset_id]
            plan = plans[dataset_id]
            if runtime.exists(plan["bucket"], plan["receipt_key"]):
                _register(runtime, dataset_id, results[dataset_id])
            else:
                results[dataset_id].update(status="scale_failed", detail=f"Job {state}")
        if not (pending or active):
            break
        if clock() >= deadline:
            for dataset_id in active:
                results[dataset_id]["status"] = "running"
            for plan in pending:
                results[plan["dataset_id"]]["status"] = "deferred"
            break
        sleep(settings.poll_seconds)
    return _summary(results)


def _summary(results: Mapping[str, dict[str, Any]]) -> dict[str, Any]:
    """Return the count of the maps in each state and their results."""

    counts: dict[str, int] = {}
    for result in results.values():
        counts[result["status"]] = counts.get(result["status"], 0) + 1
    return {"counts": dict(sorted(counts.items())), "maps": list(results.values())}


__all__ = [
    "FAILED_STATES",
    "MAX_ACTIVE_JOBS",
    "SCALE_APPLICATION",
    "SCALE_STAGE",
    "ScaleRuntime",
    "ScaleSettings",
    "build_scale_job",
    "scale_maps",
    "scaled_maps",
    "single_flight_candidates",
    "scratch_gib",
]
