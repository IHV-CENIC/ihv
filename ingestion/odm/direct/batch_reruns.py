"""Add reruns of published direct-ODM sets to the approval manifest.

``add_rerun_entry`` appends one rerun entry. The batch tick then runs it like any entry. Its
Jobs take new names from the rerun dataset ID, its outputs go below ``derivatives/odm-<token>``
of the published set, and its product registers unlisted, so the published map stays as it is.
``add_rerun_requests`` adds several reruns for the Dagster rerun job, and one refused request
does not stop the others. :mod:`ingestion.odm.direct.rerun_promotion` swaps the public record
after the review. Adding a rerun deletes no object and sends no S3 delete.

The Dagster jobs that write the manifest share one tag concurrency limit, so they never run at
the same time. ``add`` still checks that no other manifest run is active before and after its
atomic write.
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
from common.values.time_helpers import utc_now_iso as _utc_now_iso
from ingestion.odm.direct import retry_policy
from ingestion.odm.direct.batch_approval import approval_entry_for_set
from ingestion.odm.direct.entry_outputs import entry_output_prefix
from ingestion.odm.direct.pose_recipe import pose_recipe_mode
from ingestion.odm.direct.processor_stages import STAGED_WORKSPACE_MODE
from ingestion.odm.sorted.planning import build_sorted_odm_pipeline_report
from ingestion.odm.sorted.publication import public_asset_is_available
from ingestion.storage.media_storage_paths import odm_run_folder
from ingestion.storage.s3_clients import DEFAULT_PROFILE, s3_client

# Each Dagster job that writes the approval manifest carries this tag. The run coordinator
# admits one such run at a time.
MANIFEST_RUN_TAG = "map/direct-odm-manifest"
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
    "auto_promote": (bool,),
    "heading_offset": (int, float),
    "keep_workspace": (bool,),
    "odm_stage_memory_gib": (int,),
    "pose_recipe": (str,),
    "workspace_mode": (str,),
}
# A rerun may run ODM in a fresh node-local workspace or as stage Jobs on the West claim.
_RERUN_WORKSPACE_MODES = ("node_local", STAGED_WORKSPACE_MODE)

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
        active_runs: Returns the IDs of other active runs that write the manifest.
        overrides: Optional ``pose_recipe``, ``keep_workspace``, ``odm_stage_memory_gib``,
            or ``workspace_mode``.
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


def add_rerun_requests(
    requests: Sequence[Mapping[str, Any]],
    *,
    approval_manifest_path: str | Path,
    report_root: str | Path,
    approved_by: str,
    active_runs: ActiveRuns,
    **checks: Any,
) -> dict[str, list[dict[str, Any]]]:
    """Add one rerun entry for each request, and report each refusal with its reason.

    Each request names ``dataset_id``, ``run_token``, and ``reason``. It may set the overrides
    of :func:`add_rerun_entry` and ``metadata_report``. A refused request leaves the manifest
    as it was and does not stop the requests after it.

    Args:
        requests: Rerun requests in the order to add them.
        approval_manifest_path: Durable direct-ODM approval manifest.
        report_root: Root for the operator audits.
        approved_by: Who approves the reruns.
        active_runs: Returns the IDs of other active manifest runs.
        **checks: Optional ``prefix_is_empty`` and ``public_asset_probe`` test doubles.

    Returns:
        ``added`` with the result of each new entry, ``refused`` with the dataset ID, token,
        and reason of each refusal, and ``overlapping`` with each entry that a run may have
        read during its write.
    """

    summary: dict[str, list[dict[str, Any]]] = {"added": [], "refused": [], "overlapping": []}
    for request in requests:
        dataset_id = str(request.get("dataset_id") or "")
        run_token = str(request.get("run_token") or "")
        try:
            result = add_rerun_entry(
                approval_manifest_path=approval_manifest_path,
                report_root=report_root,
                dataset_id=dataset_id,
                run_token=run_token,
                reason=str(request.get("reason") or ""),
                approved_by=approved_by,
                active_runs=active_runs,
                overrides={
                    name: request[name]
                    for name in _OVERRIDE_TYPES
                    if request.get(name) is not None
                },
                metadata_report_path=request.get("metadata_report") or None,
                **checks,
            )
        except Exception as error:  # One refused request must not stop the others.
            summary["refused"].append(
                {
                    "dataset_id": dataset_id,
                    "run_token": run_token,
                    "reason": f"{type(error).__name__}: {error}",
                }
            )
            continue
        summary["added"].append(result)
        if result.get("active_runs_after_write"):
            summary["overlapping"].append(result)
    return summary


def dagster_active_manifest_runs(url: str = DAGSTER_GRAPHQL_URL) -> list[str]:
    """Return the IDs of queued, starting, or running Dagster runs that write the manifest.

    Raises:
        RuntimeError: If Dagster does not answer with a run list.
    """

    query = (
        f'query {{runsOrError(filter:{{tags:[{{key:"{MANIFEST_RUN_TAG}",value:"true"}}],'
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
    """Refuse a manifest write while another run may load or write the manifest."""

    if run_ids:
        raise ValueError(
            f"a direct-ODM manifest run is active: {', '.join(run_ids)};"
            " try again after it ends"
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
        if name == "workspace_mode" and value not in _RERUN_WORKSPACE_MODES:
            modes = " or ".join(_RERUN_WORKSPACE_MODES)
            raise ValueError(f"rerun override workspace_mode must be {modes}: {value!r}")
        checked[name] = value
    return checked


__all__ = [
    "DAGSTER_GRAPHQL_URL",
    "MANIFEST_RUN_TAG",
    "add_rerun_entry",
    "add_rerun_requests",
    "dagster_active_manifest_runs",
    "s3_prefix_is_empty",
]
