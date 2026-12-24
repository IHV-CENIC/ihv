"""Rerun a published direct-ODM set with the current recipe, and promote the result.

``add`` appends a rerun entry to the approval manifest. The batch tick then runs it like any
entry. Its Jobs take new names from the rerun dataset ID, its outputs go below
``derivatives/odm-<token>`` of the published set, and its product registers unlisted, so the
published map stays as it is. ``promote`` swaps the public record after our review: the rerun
product becomes listed, and each earlier record of the set stays in the catalog, unlisted and
marked ``superseded_by``. Its STAC item first gets a checked copy in the archive collection
``<collection>-superseded``. Neither action deletes an object or sends an S3 delete.

The tick and the retry owner also write the manifest, and nothing locks it. So ``add`` checks
that no ``map_direct_odm_batch_job`` run is active before and after its atomic write.
"""

from __future__ import annotations

import copy
import json
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from common.io.json_helpers import (
    load_json_object as _load_json_object,
    write_json_object_atomically as _write_json_object_atomically,
)
from common.s3.uri import parse_s3_uri
from common.values.time_helpers import utc_now_iso as _utc_now_iso
from ingestion.catalog.stac.collection_definitions import stac_collection_id
from ingestion.odm.direct import retry_policy
from ingestion.odm.direct.batch_approval import approval_entry_for_set
from ingestion.odm.direct.entry_outputs import entry_output_prefix, entry_run_token
from ingestion.odm.direct.orthophoto_quality_catalog import (
    quality_review_location,
    read_review,
)
from ingestion.odm.direct.pose_recipe import pose_recipe_mode
from ingestion.odm.sorted.planning import build_sorted_odm_pipeline_report
from ingestion.odm.sorted.publication import public_asset_is_available
from ingestion.storage.media_storage_paths import odm_run_folder, published_cog_key
from ingestion.storage.s3_clients import DEFAULT_PROFILE, s3_client
from ingestion.workflows.pipeline import set_dataset_listing

BATCH_JOB_NAME = "map_direct_odm_batch_job"
DAGSTER_GRAPHQL_URL = "http://map-dagster-webserver:3000/graphql"
_BUCKET = "ihv-cenic"
_MAX_RESPONSE_BYTES = 1024 * 1024
# Fields of a source entry that belong to its own run, or to an orthophoto recovery that reuses
# its own reconstruction. A rerun takes a fresh approval and execution and the full recipe.
_RUN_FIELDS = frozenset(
    {"approval", "execution", "odm_orthophoto_settings", "odm_orthophoto_strategy"}
)
_OVERRIDE_TYPES: dict[str, tuple[type, ...]] = {
    "allow_oblique": (bool,),
    "heading_offset": (int, float),
    "keep_workspace": (bool,),
    "odm_stage_memory_gib": (int,),
    "pose_recipe": (str,),
}

ActiveRuns = Callable[[], Sequence[str]]


def add_rerun_entry(
    *,
    approval_manifest_path: str | Path,
    report_root: str | Path,
    dataset_id: str,
    run_token: str,
    reason: str,
    approved_by: str,
    active_runs: ActiveRuns,
    overrides: Mapping[str, Any] | None = None,
    metadata_report_path: str | Path | None = None,
    prefix_is_empty: Callable[[str], bool] | None = None,
    public_asset_probe: Callable[[str], bool] = public_asset_is_available,
    added_at: str | None = None,
) -> dict[str, Any]:
    """Add one approved rerun of a published set to the manifest.

    A ``completed`` entry gives the fields of the rerun. A set whose entry failed, or that has
    no entry, needs the sorted-media metadata report and a published COG that answers. Its
    fields come from the failed entry or from the report, as a new approval builds them.

    Args:
        approval_manifest_path: Durable direct-ODM approval manifest.
        report_root: Root for the operator audit.
        dataset_id: Source dataset ID of the published set.
        run_token: Token of the rerun. The rerun ID is ``<dataset_id>-<token>``.
        reason: Why we rerun the set.
        approved_by: Who approves the rerun.
        active_runs: Returns the IDs of active ``map_direct_odm_batch_job`` runs.
        overrides: Optional ``pose_recipe``, ``keep_workspace``, or ``odm_stage_memory_gib``.
        metadata_report_path: Sorted-media metadata report, for a set with no completed entry.
        prefix_is_empty: Returns whether an S3 prefix holds no object. Default: an S3 list.
        public_asset_probe: Returns whether a public COG URL answers.
        added_at: Optional UTC timestamp for deterministic output.

    Returns:
        The rerun ID, its source, token, output prefix, and state, and any run that became
        active during the write.

    Raises:
        ValueError: If a run is active, the source cannot be rerun, the token or an override
            is not valid, the rerun ID exists, or the rerun folder already holds objects.
    """

    token, reason, approved_by = run_token.strip(), reason.strip(), approved_by.strip()
    if not token or not reason or not approved_by:
        raise ValueError("a rerun needs a token, a reason, and an approver")
    odm_run_folder(token)
    _require_no_active_run(active_runs())
    manifest_path = Path(approval_manifest_path)
    manifest = _load_json_object(manifest_path)
    candidates = manifest.setdefault("candidates", [])
    rerun_id = f"{dataset_id}-{token}"
    if any(
        isinstance(item, Mapping) and item.get("dataset_id") == rerun_id for item in candidates
    ):
        raise ValueError(f"the manifest already has the rerun entry: {rerun_id}")
    source, basis = _rerun_source(
        candidates, dataset_id, metadata_report_path, public_asset_probe
    )
    entry = {
        key: copy.deepcopy(value) for key, value in source.items() if key not in _RUN_FIELDS
    }
    entry.update(_checked_overrides(overrides or {}))
    at = added_at or _utc_now_iso(timespec="seconds")
    entry.update(
        dataset_id=rerun_id,
        rerun_of=dataset_id,
        run_token=token,
        approval={
            "approved_at": at,
            "approved_by": approved_by,
            "reason": reason,
            "status": "approved",
        },
        execution={"state": "queued", "report_paths": {}},
    )
    output_prefix = entry_output_prefix(entry)
    pose_recipe_mode(entry, require_metadata=True)
    if not (prefix_is_empty or s3_prefix_is_empty)(output_prefix):
        raise ValueError(f"the rerun folder already holds objects: {output_prefix}/")
    candidates.append(entry)
    _write_json_object_atomically(manifest_path, manifest)
    later_runs = list(active_runs())
    result = {
        "dataset_id": rerun_id,
        "output_prefix": output_prefix,
        "rerun_of": dataset_id,
        "run_token": token,
        "source_basis": basis,
        "state": "queued",
        **({"active_runs_after_write": later_runs} if later_runs else {}),
    }
    _write_json_object_atomically(
        retry_policy.operator_audit_path(report_root, "rerun-audits", at, rerun_id),
        {
            **result,
            "approved_by": approved_by,
            "at": at,
            "dropped_fields": sorted(_RUN_FIELDS.intersection(source)),
            "manifest": str(manifest_path),
            "operation": "direct_odm_rerun_added",
            "overrides": dict(overrides or {}),
            "reason": reason,
        },
    )
    return result


def promote_rerun(
    *,
    approval_manifest_path: str | Path,
    report_root: str | Path,
    dataset_id: str,
    reason: str,
    store: Any,
    accept_flagged: bool = False,
    dry_run: bool = False,
    public_asset_probe: Callable[[str], bool] = public_asset_is_available,
    review_reader: Callable[[str], Mapping[str, Any] | None] = read_review,
    promoted_at: str | None = None,
) -> dict[str, Any]:
    """List a reviewed rerun product and retire the earlier records of its set.

    The command reads the manifest and changes only the catalog. First the STAC item of each
    earlier record of the set that is still listed, or not yet marked, gets an archive copy in
    ``<collection>-superseded`` with ``superseded_by`` and ``superseded_at``, and each copy
    must read back. Only then does the rerun product become listed with ``supersedes``, and
    each earlier record become unlisted with the same two fields. Its live STAC item then
    goes, and the catalog audit keeps it. A failed archive copy stops the command before any
    listing changes.

    Args:
        approval_manifest_path: Durable direct-ODM approval manifest.
        report_root: Root for the operator audit.
        dataset_id: ID of the rerun entry, ``<source dataset ID>-<token>``.
        reason: Why we promote the rerun.
        store: Catalog backend that holds both records.
        accept_flagged: Whether a flagged quality review may still promote.
        dry_run: Whether to return the planned changes without writing.
        public_asset_probe: Returns whether a public COG URL answers.
        review_reader: Returns the quality review of a COG in S3, or None when it has none.
        promoted_at: Optional UTC timestamp for deterministic output.

    Returns:
        The rerun product, the retired records, the review evidence, and the mode.

    Raises:
        ValueError: If the entry is not a completed rerun, its COG does not answer, its review
            is missing, failed, or flagged without ``accept_flagged``, or its catalog records
            do not match.
        RuntimeError: If an archive copy does not read back. No listing has changed then.
    """

    reason = reason.strip()
    if not reason:
        raise ValueError("a promotion needs a reason")
    manifest = _load_json_object(Path(approval_manifest_path))
    entry = retry_policy.manifest_entry(manifest, dataset_id)
    token = entry_run_token(entry)
    execution = entry.get("execution")
    if token is None or not isinstance(execution, Mapping):
        raise ValueError(f"promote needs a rerun entry: {dataset_id}")
    if execution.get("state") != "completed":
        raise ValueError(f"promote needs a completed rerun: {dataset_id}")
    plan = _load_json_object(Path(str(dict(execution.get("report_paths") or {})["plan"])))
    product = dict((plan.get("orthomosaic_products") or [{}])[0])
    run = dict(dict(product.get("processing_metadata") or {}).get("odm_run") or {})
    _, key = parse_s3_uri(str(product.get("storage_uri") or "s3://missing/"))
    if run.get("run_token") != token or key != published_cog_key(entry_output_prefix(entry)):
        raise ValueError("the rerun plan does not name the rerun COG")
    rerun_id, published_id = str(product["dataset_id"]), str(run["rerun_of"])
    if not public_asset_probe(str(product["public_asset_uri"])):
        raise ValueError(f"the rerun COG does not answer: {product['public_asset_uri']}")
    review_uri = quality_review_location(str(product["storage_uri"]))
    review = review_reader(str(product["storage_uri"]))
    if review is None:
        raise ValueError(f"the rerun has no quality review: {review_uri}")
    status = review.get("status")
    if status not in {"clean", "flagged"}:
        raise ValueError(f"the quality review did not finish: {status!r}")
    if status == "flagged" and not accept_flagged:
        raise ValueError("the quality review is flagged; give --accept-flagged after review")
    rerun = _catalog_record(store, rerun_id)
    if rerun is None or rerun.data.get("storage_uri") != product["storage_uri"]:
        raise ValueError(f"the rerun product is not registered at its COG: {rerun_id}")
    if _catalog_record(store, published_id) is None:
        raise ValueError(
            f"the published record of the set is not in the catalog: {published_id}"
        )
    family = [published_id] + [
        f"{published_id}-{item['run_token']}"
        for item in manifest.get("candidates", [])
        if isinstance(item, Mapping)
        and item is not entry
        and item.get("rerun_of") == entry.get("rerun_of")
        and isinstance(item.get("run_token"), str)
    ]
    retired = []
    for other_id in family:
        other = _catalog_record(store, other_id)
        if other is not None and (other.stac_listed or "superseded_by" not in other.data):
            retired.append(other)
    at = promoted_at or _utc_now_iso(timespec="seconds")
    result = {
        "dataset_id": rerun_id,
        "dry_run": dry_run,
        "retired": [other.dataset_id for other in retired],
        "review": {
            "accepted_flagged": status == "flagged",
            "flags": list(review.get("flags") or []),
            "status": status,
            "uri": review_uri,
        },
        "supersedes": sorted({published_id, *(other.dataset_id for other in retired)}),
    }
    if dry_run:
        return result
    superseded = {"superseded_by": rerun_id, "superseded_at": at}
    result["archived"] = [
        other.dataset_id
        for other in retired
        if store.stac.archive_item(other.dataset_id, stac_collection_id(other), superseded)
    ]
    set_dataset_listing(
        store,
        rerun_id,
        listed=True,
        changes={"supersedes": result["supersedes"]},
        event="dataset_promoted",
    )
    for other in retired:
        set_dataset_listing(
            store,
            other.dataset_id,
            listed=False,
            changes=superseded,
            event="dataset_superseded",
        )
    _write_json_object_atomically(
        retry_policy.operator_audit_path(report_root, "rerun-audits", at, rerun_id, "promote"),
        {
            **result,
            "at": at,
            "entry": dataset_id,
            "manifest": str(approval_manifest_path),
            "operation": "direct_odm_rerun_promoted",
            "reason": reason,
        },
    )
    return result


def dagster_active_batch_runs(url: str = DAGSTER_GRAPHQL_URL) -> list[str]:
    """Return the IDs of queued, starting, or running direct-ODM batch runs.

    Raises:
        RuntimeError: If Dagster does not answer with a run list.
    """

    query = (
        f'query {{runsOrError(filter:{{pipelineName:"{BATCH_JOB_NAME}",'
        "statuses:[CANCELING,MANAGED,NOT_STARTED,QUEUED,STARTED,STARTING]},limit:21)"
        "{__typename ... on Runs{results{runId}}}}"
    )
    request = urllib.request.Request(
        url,
        data=json.dumps({"query": query}).encode(),
        headers={"Content-Type": "application/json"},
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=30) as response:
        raw = response.read(_MAX_RESPONSE_BYTES + 1)
    data = json.loads(raw) if len(raw) <= _MAX_RESPONSE_BYTES else {}
    runs = dict(data.get("data") or {}).get("runsOrError") or {}
    if data.get("errors") or runs.get("__typename") != "Runs":
        raise RuntimeError("Dagster did not return the active direct-ODM runs")
    return [str(run["runId"]) for run in runs.get("results") or []]


def s3_prefix_is_empty(prefix: str) -> bool:
    """Return whether no object of the bucket starts with ``<prefix>/``."""

    listing = s3_client(DEFAULT_PROFILE).list_objects_v2(
        Bucket=_BUCKET, Prefix=prefix.rstrip("/") + "/", MaxKeys=1
    )
    return not listing.get("KeyCount")


def _require_no_active_run(run_ids: Sequence[str]) -> None:
    """Refuse a manifest write while a batch run may load or write the manifest."""

    if run_ids:
        raise ValueError(
            f"a {BATCH_JOB_NAME} run is active: {', '.join(run_ids)}; try again after it ends"
        )


def _rerun_source(
    candidates: Sequence[Any],
    dataset_id: str,
    metadata_report_path: str | Path | None,
    public_asset_probe: Callable[[str], bool],
) -> tuple[Mapping[str, Any], str]:
    """Return the entry fields that a rerun starts from, and the evidence of publication.

    Raises:
        ValueError: If the set has a rerun or an active entry, or has no completed entry and
            no metadata report or published COG.
    """

    entries = [
        item
        for item in candidates
        if isinstance(item, Mapping) and item.get("dataset_id") == dataset_id
    ]
    if len(entries) > 1:
        raise ValueError(f"the manifest has more than one entry: {dataset_id}")
    entry = entries[0] if entries else None
    if entry is not None and (entry.get("run_token") or entry.get("rerun_of")):
        raise ValueError(f"rerun the source entry, not a rerun: {entry.get('rerun_of')}")
    state = str(dict(entry.get("execution") or {}).get("state") or "queued") if entry else None
    if entry is not None and state == "completed":
        return entry, "completed_entry"
    if state not in {None, "failed"}:
        raise ValueError(f"the entry is not completed or failed: {dataset_id} is {state}")
    if metadata_report_path is None:
        raise ValueError(
            f"{dataset_id} has no completed entry; give --metadata-report of a published set"
        )
    metadata = _load_json_object(Path(metadata_report_path))
    plan = build_sorted_odm_pipeline_report(metadata, selected_set_id=dataset_id)
    products = plan.get("orthomosaic_products") or []
    if len(products) != 1 or not public_asset_probe(str(products[0]["public_asset_uri"])):
        raise ValueError(f"the set has no published COG to rerun: {dataset_id}")
    if entry is not None:
        return entry, "published_cog_failed_entry"
    return approval_entry_for_set(metadata, dataset_id), "published_cog_metadata_report"


def _checked_overrides(overrides: Mapping[str, Any]) -> dict[str, Any]:
    """Return the rerun overrides after a type check of each value.

    Raises:
        ValueError: If a name is not an override, or a value has the wrong type.
    """

    checked: dict[str, Any] = {}
    for name, value in overrides.items():
        expected = _OVERRIDE_TYPES.get(name)
        if expected is None:
            raise ValueError(f"unsupported rerun override: {name}")
        if type(value) not in expected or (name == "odm_stage_memory_gib" and value <= 0):
            kind = " or ".join(item.__name__ for item in expected)
            raise ValueError(f"rerun override {name} must be a {kind}: {value!r}")
        checked[name] = value
    return checked


def _catalog_record(store: Any, dataset_id: str) -> Any | None:
    """Load one catalog record, or return None when the catalog has none."""

    try:
        return store.dataset_queries.load(dataset_id)
    except FileNotFoundError:
        return None


__all__ = [
    "BATCH_JOB_NAME",
    "DAGSTER_GRAPHQL_URL",
    "add_rerun_entry",
    "dagster_active_batch_runs",
    "promote_rerun",
    "s3_prefix_is_empty",
]
