"""Declare the Dagster jobs that rerun a published direct-ODM set and promote its map.

``map_direct_odm_rerun_job`` adds one rerun entry to the approval manifest for each request of
its run config. It reads the catalog once, and the sorted-media metadata report of the batch,
so each entry reads its set in the folder that holds it now. A request with ``map_id`` reruns
the processing group of a map of several sets, and reads each of its sets that way. A refused
request does not stop the others, and the run fails when any request was refused, so we see
it. The batch tick then runs each entry. It promotes an entry with ``auto_promote: true`` after
a clean quality review. ``map_direct_odm_retry_job`` retries the failed stage of one entry in
the workspace that the failure kept. After a review stop of the heading check, it can also
give the entry a recipe choice, such as the check record that we reviewed.
``map_direct_odm_promote_job`` promotes one rerun by hand, for example after we review a
flagged map.
``map_direct_odm_requeue_publication_job`` sends entries that the coverage review failed back
to registration, so the next tick reviews their finished COGs again with no new ODM run.

Each job carries the manifest run tag of the batch job. The run coordinator admits one run with
that tag at a time, so no two of these runs write the manifest together. Each job still checks
for another started manifest run before it writes.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ingestion.catalog.catalog_backends import catalog_store_from_settings
from ingestion.dagster.direct_odm.batch_config import (
    DIRECT_ODM_BATCH_DEFAULTS as _DEFAULTS,
)
from ingestion.dagster.direct_odm.run_tags import DIRECT_ODM_RUN_TAGS, MANIFEST_RUN_TAG
from ingestion.odm.direct.batch_process_job import DEFAULT_ODM_MESH_SIZE
from ingestion.odm.direct.batch_reruns import RerunCatalog, add_rerun_requests
from ingestion.odm.direct.batch_retries import retry_failed_direct_odm_entry
from ingestion.odm.direct.pose_recipe import HEADING_CHECK_RECORDS, RECIPE_CHOICE_FIELDS
from ingestion.odm.direct.publication_requeue import requeue_publications
from ingestion.odm.direct.rerun_promotion import promote_manifest_entry

from dagster import (  # type: ignore[import-not-found]
    Bool,
    DagsterRunStatus,
    Failure,
    Field,
    Float,
    Int,
    MetadataValue,
    Out,
    Output,
    RunsFilter,
    Shape,
    String,
    job,
    op,
)

_STARTED = [DagsterRunStatus.STARTING, DagsterRunStatus.STARTED, DagsterRunStatus.CANCELING]
_MANIFEST_FIELDS = {
    "approval_manifest_path": Field(
        String,
        default_value=_DEFAULTS["approval_manifest_path"],
        description="Durable direct-ODM approval manifest.",
    ),
    "report_root": Field(
        String,
        default_value=_DEFAULTS["report_root"],
        description="Root for the operator audits.",
    ),
    "store_kind": Field(String, default_value="live", description="Catalog backend."),
    "store_root": Field(String, default_value=_DEFAULTS["store_root"]),
}
_REQUEST = Shape(
    {
        "dataset_id": Field(
            String,
            is_required=False,
            description="Source dataset ID of the published set. Give it or map_id.",
        ),
        "map_id": Field(
            String,
            is_required=False,
            description="ID of a published map of several sets: rerun its processing group.",
        ),
        "run_token": Field(String, description="Token of the rerun folder and dataset ID."),
        "reason": Field(String, description="Why we rerun the set."),
        "allow_oblique": Field(Bool, is_required=False),
        "heading_offset": Field(Float, is_required=False),
        "pose_recipe": Field(String, is_required=False),
        "keep_workspace": Field(Bool, is_required=False),
        "workspace_mode": Field(
            String,
            is_required=False,
            description="node_local, or cephfs_staged for stage Jobs on the West claim.",
        ),
        "metadata_report": Field(
            String,
            is_required=False,
            description="Sorted-media metadata report in place of the report of the job.",
        ),
        "auto_promote": Field(
            Bool,
            is_required=False,
            description="Let the batch tick promote the rerun after a clean quality review.",
        ),
        "accept_heading_scatter": Field(
            Bool,
            is_required=False,
            description="Pass the scatter tests of the pose recipe. It refuses auto_promote.",
        ),
        "odm_mesh_size": Field(
            Int,
            is_required=False,
            description=(
                f"Vertices of the ODM 2.5D mesh. Our default is {DEFAULT_ODM_MESH_SIZE},"
                " and the ODM default is 200000."
            ),
        ),
        "reuse_workspace_of": Field(
            String,
            is_required=False,
            description=(
                "A completed run of the same set: start at the products stage from its"
                " uploaded workspace, with its pose choices."
            ),
        ),
    }
)


def other_manifest_runs(instance: Any, run_id: str) -> list[str]:
    """Return the IDs of the other started runs that carry the manifest run tag."""

    runs = instance.get_runs(
        filters=RunsFilter(statuses=_STARTED, tags={MANIFEST_RUN_TAG: "true"})
    )
    return [run.run_id for run in runs if run.run_id != run_id]


@op(
    name="add_direct_odm_reruns",
    config_schema={
        "approved_by": Field(String, description="Who approves the reruns."),
        "requests": Field([_REQUEST], description="One request for each rerun."),
        "metadata_report": Field(
            String,
            default_value=_DEFAULTS["metadata_report_path"],
            description="Sorted-media metadata report that the batch tick reads.",
        ),
        **_MANIFEST_FIELDS,
    },
    out=Out(dict),
)
def add_direct_odm_reruns(context) -> Output[dict[str, Any]]:
    """Add one rerun entry for each request, and fail the run when any request was refused.

    Args:
        context: Dagster op context with the rerun requests in its config.

    Returns:
        The added entries and the refusals, also as op metadata.

    Raises:
        Failure: If a request was refused, or another manifest run may have read the
            manifest during a write. Each other request is added.
    """

    config = context.op_config
    store = catalog_store_from_settings(
        store_kind=config["store_kind"], store_root=config["store_root"]
    )
    try:
        catalog = RerunCatalog.from_store(store)
    finally:
        _close(store)
    summary = add_rerun_requests(
        config["requests"],
        approval_manifest_path=config["approval_manifest_path"],
        report_root=config["report_root"],
        approved_by=config["approved_by"],
        active_runs=lambda: other_manifest_runs(context.instance, context.run_id),
        metadata_report_path=config["metadata_report"],
        catalog=catalog,
    )
    metadata = {name: MetadataValue.json(rows) for name, rows in summary.items()}
    if summary["refused"] or summary["overlapping"]:
        raise Failure(
            description=(
                f"{len(summary['refused'])} of {len(config['requests'])} rerun requests were"
                f" refused, and {len(summary['overlapping'])} added entries overlapped a run"
            ),
            metadata=metadata,
        )
    return Output(summary, metadata=metadata)


@op(
    name="retry_direct_odm_entry",
    config_schema={
        "dataset_id": Field(String, description="ID of the failed entry."),
        "retry_token": Field(String, description="Token of the retry Job name."),
        "reason": Field(String, description="Why we retry the entry."),
        "heading_offset": Field(
            Float, is_required=False, description="Heading offset in degrees for the entry."
        ),
        "reviewed_heading_check": Field(
            String,
            is_required=False,
            description=f"Reviewed check record in the workspace: {HEADING_CHECK_RECORDS}.",
        ),
        "accept_heading_scatter": Field(
            Bool,
            is_required=False,
            description="Pass the scatter tests of the pose recipe. It refuses auto_promote.",
        ),
        "approval_manifest_path": _MANIFEST_FIELDS["approval_manifest_path"],
        "report_root": _MANIFEST_FIELDS["report_root"],
    },
    out=Out(dict),
)
def retry_direct_odm_entry(context) -> Output[dict[str, Any]]:
    """Retry the failed stage of one entry, with the recipe choices of the config.

    Args:
        context: Dagster op context with the failed entry in its config.

    Returns:
        The entry, the retry Job name, and the new state, also as op metadata.

    Raises:
        Failure: If another manifest run has started, or the retry was refused.
    """

    config = context.op_config
    others = other_manifest_runs(context.instance, context.run_id)
    if others:
        raise Failure(description=f"another manifest run has started: {', '.join(others)}")
    try:
        result = retry_failed_direct_odm_entry(
            approval_manifest_path=config["approval_manifest_path"],
            report_root=config["report_root"],
            dataset_id=config["dataset_id"],
            retry_token=config["retry_token"],
            reason=config["reason"],
            recipe_changes={
                name: config[name] for name in RECIPE_CHOICE_FIELDS if name in config
            },
        )
    except ValueError as error:
        raise Failure(description=str(error)) from error
    return Output(result, metadata={"retry": MetadataValue.json(result)})


@op(
    name="promote_direct_odm_rerun",
    config_schema={
        "dataset_id": Field(String, description="ID of the rerun entry."),
        "reason": Field(String, description="Why we promote the rerun."),
        "accept_flagged": Field(
            Bool, default_value=False, description="Promote a flagged review after ours."
        ),
        **_MANIFEST_FIELDS,
    },
    out=Out(dict),
)
def promote_direct_odm_rerun(context) -> Output[dict[str, Any]]:
    """Promote one reviewed rerun and record the promotion on its entry.

    Args:
        context: Dagster op context with the rerun entry in its config.

    Returns:
        The promotion result, also as op metadata.

    Raises:
        Failure: If another manifest run has started.
    """

    config = context.op_config
    others = other_manifest_runs(context.instance, context.run_id)
    if others:
        raise Failure(description=f"another manifest run has started: {', '.join(others)}")
    store = catalog_store_from_settings(
        store_kind=config["store_kind"], store_root=config["store_root"]
    )
    try:
        result = promote_manifest_entry(
            approval_manifest_path=config["approval_manifest_path"],
            report_root=config["report_root"],
            dataset_id=config["dataset_id"],
            reason=config["reason"],
            store=store,
            record_by="map_direct_odm_promote_job",
            accept_flagged=config["accept_flagged"],
        )
    finally:
        _close(store)
    return Output(result, metadata={"promotion": MetadataValue.json(_summary(result))})


@op(
    name="requeue_direct_odm_publications",
    config_schema={
        "dataset_ids": Field([String], description="IDs of the entries to requeue."),
        "approved_by": Field(String, description="Who approves the requeue."),
        "reason": Field(String, description="Why we requeue the entries."),
        "approval_manifest_path": _MANIFEST_FIELDS["approval_manifest_path"],
        "report_root": _MANIFEST_FIELDS["report_root"],
    },
    out=Out(dict),
)
def requeue_direct_odm_publications(context) -> Output[dict[str, Any]]:
    """Send each entry that the coverage review failed back to registration.

    Args:
        context: Dagster op context with the entry IDs in its config.

    Returns:
        The requeued entries and the refusals, also as op metadata.

    Raises:
        Failure: If another manifest run has started, or an entry was refused. Each other
            entry is requeued.
    """

    config = context.op_config
    try:
        summary = requeue_publications(
            config["dataset_ids"],
            approval_manifest_path=config["approval_manifest_path"],
            report_root=config["report_root"],
            approved_by=config["approved_by"],
            reason=config["reason"],
            active_runs=lambda: other_manifest_runs(context.instance, context.run_id),
        )
    except ValueError as error:
        raise Failure(description=str(error)) from error
    metadata = {name: MetadataValue.json(rows) for name, rows in summary.items()}
    if summary["refused"]:
        raise Failure(
            description=f"{len(summary['refused'])} of {len(config['dataset_ids'])} refused",
            metadata=metadata,
        )
    return Output(summary, metadata=metadata)


def _close(store: Any) -> None:
    """Close a catalog backend that holds a connection."""

    close = getattr(store, "close", None)
    if callable(close):
        close()


def _summary(result: Mapping[str, Any]) -> dict[str, Any]:
    """Return the fields of a promotion that the run page shows."""

    return {name: result[name] for name in ("dataset_id", "archived", "supersedes", "audit")}


@job(
    name="map_direct_odm_rerun_job",
    tags=DIRECT_ODM_RUN_TAGS,
    description="Add reruns of published direct-ODM sets to the approval manifest.",
)
def map_direct_odm_rerun_job() -> None:
    """Add the rerun entries of the run config."""

    add_direct_odm_reruns()


@job(
    name="map_direct_odm_retry_job",
    tags=DIRECT_ODM_RUN_TAGS,
    description="Retry the failed stage of one direct-ODM entry in its kept workspace.",
)
def map_direct_odm_retry_job() -> None:
    """Retry the failed entry of the run config."""

    retry_direct_odm_entry()


@job(
    name="map_direct_odm_promote_job",
    tags=DIRECT_ODM_RUN_TAGS,
    description="Promote one reviewed rerun of a published direct-ODM set.",
)
def map_direct_odm_promote_job() -> None:
    """Promote the rerun entry of the run config."""

    promote_direct_odm_rerun()


@job(
    name="map_direct_odm_requeue_publication_job",
    tags=DIRECT_ODM_RUN_TAGS,
    description="Send entries that the coverage review failed back to registration.",
)
def map_direct_odm_requeue_publication_job() -> None:
    """Requeue the publication of the entries of the run config."""

    requeue_direct_odm_publications()


__all__ = [
    "add_direct_odm_reruns",
    "map_direct_odm_promote_job",
    "map_direct_odm_requeue_publication_job",
    "map_direct_odm_rerun_job",
    "map_direct_odm_retry_job",
    "other_manifest_runs",
    "promote_direct_odm_rerun",
    "requeue_direct_odm_publications",
    "retry_direct_odm_entry",
]
