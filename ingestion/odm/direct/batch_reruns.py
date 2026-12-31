"""Add reruns of published direct-ODM sets to the approval manifest.

``add_rerun_entry`` appends one rerun entry. The entry takes the fields of the set in the
folder that holds it now, from the catalog source record and the sorted-media metadata report
(:mod:`ingestion.odm.direct.rerun_sources`). It keeps the source dataset ID as ``rerun_of`` and
names the published map that it replaces, with any alternate map of that map, as
``published_map``. A request that names ``map_id`` in place of ``dataset_id`` reruns the
processing group of a map of several sets. The batch tick then runs it like
any entry. Its Jobs take new names from the rerun dataset ID, its outputs go below
``derivatives/odm-<token>`` of the published set, and its product registers unlisted, so the
published map stays as it is. ``add_rerun_requests`` adds several reruns for the Dagster
rerun job, and one refused request does not stop the others.
:mod:`ingestion.odm.direct.rerun_promotion` swaps the public record after the review. Adding a
rerun deletes no object and sends no S3 delete.

The Dagster jobs that write the manifest share one tag concurrency limit, so they never run at
the same time. ``add`` still checks that no other manifest run is active before and after its
atomic write.
"""

from __future__ import annotations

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
from ingestion.odm.direct.batch_process_job import odm_mesh_size
from ingestion.odm.direct.batch_profiles import checked_stage_memory_gib
from ingestion.odm.direct.batch_transfer_jobs import direct_odm_workspace_output
from ingestion.odm.direct.entry_outputs import entry_output_prefix
from ingestion.odm.direct.pose_recipe import pose_recipe_mode
from ingestion.odm.direct.processor_stages import STAGED_WORKSPACE_MODE
from ingestion.odm.direct.rerun_sources import (
    RerunCatalog,
    RerunSource,
    current_group_rerun_source,
    current_rerun_source,
)
from ingestion.odm.direct.workspace_reuse import (
    REUSE_FIELD,
    reused_entry,
    with_reused_workspace,
)
from ingestion.odm.sorted.publication import public_asset_is_available
from ingestion.storage.media_storage_paths import odm_run_folder
from ingestion.storage.s3_clients import DEFAULT_PROFILE, s3_client

# Each Dagster job that writes the approval manifest carries this tag. The run coordinator
# admits one such run at a time.
MANIFEST_RUN_TAG = "map/direct-odm-manifest"
DAGSTER_GRAPHQL_URL = "http://map-dagster-webserver:3000/graphql"
_BUCKET = "ihv-cenic"
_MAX_RESPONSE_BYTES = 1024 * 1024
_OVERRIDE_TYPES: dict[str, tuple[type, ...]] = {
    "accept_heading_scatter": (bool,),
    "allow_oblique": (bool,),
    "auto_promote": (bool,),
    "heading_offset": (int, float),
    "keep_workspace": (bool,),
    "odm_mesh_size": (int,),
    "odm_stage_memory_gib": (dict,),
    "pose_recipe": (str,),
    REUSE_FIELD: (str,),
    "workspace_mode": (str,),
}
# A rerun may run ODM in a fresh node-local workspace or as stage Jobs on the West claim.
_RERUN_WORKSPACE_MODES = ("node_local", STAGED_WORKSPACE_MODE)

ActiveRuns = Callable[[], Sequence[str]]


def add_rerun_entry(
    *,
    approval_manifest_path: str | Path,
    report_root: str | Path,
    run_token: str,
    reason: str,
    approved_by: str,
    active_runs: ActiveRuns,
    metadata_report: Mapping[str, Any],
    catalog: RerunCatalog,
    dataset_id: str = "",
    map_id: str = "",
    overrides: Mapping[str, Any] | None = None,
    prefix_is_empty: Callable[[str], bool] | None = None,
    public_asset_probe: Callable[[str], bool] | None = None,
    added_at: str | None = None,
) -> dict[str, Any]:
    """Add one approved rerun of a published set to the manifest.

    The rerun reads the set in the folder that holds it now, with the counts of the current
    report. A manifest entry of the set is optional. When there is one, it must be completed
    or failed, and not a rerun. With ``map_id``, the rerun reads each set of that map of
    several sets as one processing group, and its ID starts with the source set ID of the map.

    Args:
        approval_manifest_path: Durable direct-ODM approval manifest.
        report_root: Root for the operator audit.
        run_token: Token of the rerun. The rerun ID is ``<dataset_id>-<token>``.
        reason: Why we rerun the set.
        approved_by: Who approves the rerun.
        active_runs: Returns the IDs of other active runs that write the manifest.
        metadata_report: Current sorted-media metadata report, the one the batch tick reads.
        catalog: Catalog records with the source record and the published map of the set.
        dataset_id: Source dataset ID of the published set. Give it or ``map_id``.
        map_id: Dataset ID of a published map of several sets, whose group the rerun reads.
        overrides: Optional ``pose_recipe``, ``keep_workspace``, ``odm_stage_memory_gib``,
            ``odm_mesh_size``, ``allow_oblique``, ``heading_offset``,
            ``accept_heading_scatter``, ``auto_promote``, ``workspace_mode``, or
            ``reuse_workspace_of``. ``reuse_workspace_of`` names a completed run of the same
            set: the rerun starts at the products stage from its uploaded workspace and takes
            its pose choices (:mod:`ingestion.odm.direct.workspace_reuse`).
        prefix_is_empty: Returns whether an S3 prefix holds no object. Default: an S3 list.
        public_asset_probe: Returns whether a public COG URL answers. Default: an HTTP HEAD.
        added_at: Optional UTC timestamp for deterministic output.

    Returns:
        The rerun ID, its source, token, set and output prefixes, published and alternate
        maps, and state, and any run that became active during the write.

    Raises:
        ValueError: If a run is active, the request names both or neither of ``dataset_id``
            and ``map_id``, the source cannot be rerun, the token or an override is not valid,
            the reused run does not fit the rerun, the rerun ID exists, or the rerun folder
            already holds objects.
    """

    token, reason, approved_by = run_token.strip(), reason.strip(), approved_by.strip()
    if not token or not reason or not approved_by:
        raise ValueError("a rerun needs a token, a reason, and an approver")
    if bool(dataset_id.strip()) == bool(map_id.strip()):
        raise ValueError("a rerun names a source set or a map of several sets, not both")
    odm_run_folder(token)
    checked_overrides = _checked_overrides(overrides or {})
    _require_no_active_run(active_runs())
    manifest_path = Path(approval_manifest_path)
    manifest = _load_json_object(manifest_path)
    candidates = manifest.setdefault("candidates", [])
    probe = public_asset_probe or public_asset_is_available
    group: RerunSource | None = None
    if map_id.strip():
        group = current_group_rerun_source(
            map_id.strip(),
            metadata_report=metadata_report,
            catalog=catalog,
            public_asset_probe=probe,
        )
        dataset_id = group.source_record
    rerun_id = f"{dataset_id}-{token}"
    if any(
        isinstance(item, Mapping) and item.get("dataset_id") == rerun_id for item in candidates
    ):
        raise ValueError(f"the manifest already has the rerun entry: {rerun_id}")
    source_entry = _source_entry(candidates, dataset_id)
    source = group or current_rerun_source(
        dataset_id,
        source_entry,
        metadata_report=metadata_report,
        catalog=catalog,
        public_asset_probe=probe,
    )
    at = added_at or _utc_now_iso(timespec="seconds")
    entry = {
        **source.fields,
        **checked_overrides,
        "dataset_id": rerun_id,
        "rerun_of": dataset_id,
        "run_token": token,
        "published_map": source.published_map,
        "approval": {
            "approved_at": at,
            "approved_by": approved_by,
            "reason": reason,
            "status": "approved",
        },
        "execution": {"state": "queued", "report_paths": {}},
    }
    if REUSE_FIELD in checked_overrides:
        reused = reused_entry(candidates, checked_overrides[REUSE_FIELD])
        entry = with_reused_workspace(
            entry,
            reused,
            overrides=checked_overrides,
            workspace_uri=direct_odm_workspace_output(reused),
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
        "published_map": source.published_map["dataset_id"],
        "alternate_maps": source.published_map["alternate_maps"],
        "rerun_of": dataset_id,
        "run_token": token,
        "set_prefix": entry["set_prefix"],
        "source_entry": _entry_state(source_entry),
        "state": "queued",
        **({"active_runs_after_write": later_runs} if later_runs else {}),
    }
    _write_json_object_atomically(
        retry_policy.operator_audit_path(report_root, "rerun-audits", at, rerun_id),
        {
            **result,
            "approved_by": approved_by,
            "at": at,
            "file_count": entry.get("file_count"),
            "manifest": str(manifest_path),
            "operation": "direct_odm_rerun_added",
            "overrides": checked_overrides,
            "published_map_record": source.published_map,
            "reason": reason,
            "source_record": source.source_record,
            "source_entry_set_prefix": (source_entry or {}).get("set_prefix"),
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
    metadata_report_path: str | Path,
    catalog: RerunCatalog,
    **checks: Any,
) -> dict[str, list[dict[str, Any]]]:
    """Add one rerun entry for each request, and report each refusal with its reason.

    Each request names ``run_token``, ``reason``, and ``dataset_id`` or ``map_id``. It may set
    the overrides of :func:`add_rerun_entry`, and ``metadata_report`` in place of the report of
    the batch. A refused request leaves the manifest as it was and does not stop the requests
    after it.

    Args:
        requests: Rerun requests in the order to add them.
        approval_manifest_path: Durable direct-ODM approval manifest.
        report_root: Root for the operator audits.
        approved_by: Who approves the reruns.
        active_runs: Returns the IDs of other active manifest runs.
        metadata_report_path: Sorted-media metadata report that the batch tick reads.
        catalog: Catalog records, read once for all requests.
        **checks: Optional ``prefix_is_empty`` and ``public_asset_probe`` test doubles.

    Returns:
        ``added`` with the result of each new entry, ``refused`` with the dataset ID or map
        ID, token, and reason of each refusal, and ``overlapping`` with each entry that a run
        may have read during its write.
    """

    reports: dict[str, Mapping[str, Any]] = {}
    summary: dict[str, list[dict[str, Any]]] = {"added": [], "refused": [], "overlapping": []}
    for request in requests:
        dataset_id = str(request.get("dataset_id") or "")
        map_id = str(request.get("map_id") or "")
        run_token = str(request.get("run_token") or "")
        report_path = str(request.get("metadata_report") or metadata_report_path)
        try:
            if report_path not in reports:
                reports[report_path] = _load_json_object(Path(report_path))
            result = add_rerun_entry(
                approval_manifest_path=approval_manifest_path,
                report_root=report_root,
                dataset_id=dataset_id,
                map_id=map_id,
                run_token=run_token,
                reason=str(request.get("reason") or ""),
                approved_by=approved_by,
                active_runs=active_runs,
                metadata_report=reports[report_path],
                catalog=catalog,
                overrides={
                    name: request[name]
                    for name in _OVERRIDE_TYPES
                    if request.get(name) is not None
                },
                **checks,
            )
        except Exception as error:  # One refused request must not stop the others.
            summary["refused"].append(
                {
                    "dataset_id": dataset_id or map_id,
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


def _source_entry(candidates: Sequence[Any], dataset_id: str) -> Mapping[str, Any] | None:
    """Return the manifest entry of the source, or None when the set has none.

    Raises:
        ValueError: If the manifest has more than one entry of the source, or its entry is a
            rerun, or is still in flight.
    """

    entries = [
        item
        for item in candidates
        if isinstance(item, Mapping) and item.get("dataset_id") == dataset_id
    ]
    if len(entries) > 1:
        raise ValueError(f"the manifest has more than one entry: {dataset_id}")
    entry = entries[0] if entries else None
    if entry is None:
        return None
    if entry.get("run_token") or entry.get("rerun_of"):
        raise ValueError(f"rerun the source entry, not a rerun: {entry.get('rerun_of')}")
    state = _entry_state(entry)
    if state not in {"completed", "failed"}:
        raise ValueError(f"the entry is not completed or failed: {dataset_id} is {state}")
    return entry


def _entry_state(entry: Mapping[str, Any] | None) -> str | None:
    """Return the execution state of a manifest entry, or None when there is no entry."""

    if entry is None:
        return None
    return str(dict(entry.get("execution") or {}).get("state") or "queued")


def _checked_overrides(overrides: Mapping[str, Any]) -> dict[str, Any]:
    """Return the rerun overrides after a type check of each value.

    Raises:
        ValueError: If a name is not an override, a value has the wrong type, a stage memory
            override names an unknown stage or is not a positive integer, the mesh size is
            not a positive integer, or the reused run is blank.
    """

    checked: dict[str, Any] = {}
    for name, value in overrides.items():
        expected = _OVERRIDE_TYPES.get(name)
        if expected is None:
            raise ValueError(f"unsupported rerun override: {name}")
        if type(value) not in expected:
            kind = " or ".join(item.__name__ for item in expected)
            raise ValueError(f"rerun override {name} must be a {kind}: {value!r}")
        if name == "workspace_mode" and value not in _RERUN_WORKSPACE_MODES:
            modes = " or ".join(_RERUN_WORKSPACE_MODES)
            raise ValueError(f"rerun override workspace_mode must be {modes}: {value!r}")
        if name == "odm_stage_memory_gib":
            value = checked_stage_memory_gib(value)
        if name == "odm_mesh_size":
            odm_mesh_size({name: value})
        if name == REUSE_FIELD and not value.strip():
            raise ValueError(f"rerun override {REUSE_FIELD} must name a run")
        checked[name] = value
    return checked


__all__ = [
    "DAGSTER_GRAPHQL_URL",
    "MANIFEST_RUN_TAG",
    "RerunCatalog",
    "add_rerun_entry",
    "add_rerun_requests",
    "dagster_active_manifest_runs",
    "s3_prefix_is_empty",
]
