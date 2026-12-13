"""Define nightly report and guarded direct-ODM Dagster schedules."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ingestion.dagster.config.run_config import (
    sorted_media_metadata_run_config as _sorted_media_metadata_run_config,
)
from ingestion.dagster.config.run_config import (
    unsorted_media_review_table_run_config as _unsorted_media_review_table_run_config,
)
from ingestion.dagster.direct_odm.batch_config import (
    DIRECT_ODM_BATCH_DEFAULTS as _DIRECT_ODM_BATCH_DEFAULTS,
)
from ingestion.dagster.direct_odm.batch_config import (
    map_direct_odm_batch_run_config as _map_direct_odm_batch_run_config,
)
from ingestion.dagster.review.approval_probe import approval_manifest_exists

from dagster import (  # type: ignore[import-not-found]
    DagsterRunStatus,
    DefaultScheduleStatus,
    RunRequest,
    RunsFilter,
    ScheduleEvaluationContext,
    SkipReason,
    schedule,
)

_DIRECT_ODM_ACTIVE_RUN_STATUSES = tuple(
    status
    for status in DagsterRunStatus
    if status
    not in {
        DagsterRunStatus.SUCCESS,
        DagsterRunStatus.FAILURE,
        DagsterRunStatus.CANCELED,
    }
)


def _direct_odm_batch_has_active_run(instance: Any) -> bool:
    """Return whether an earlier direct-ODM schedule run is still nonterminal."""
    return (
        instance.get_runs_count(
            RunsFilter(
                job_name="map_direct_odm_batch_job",
                statuses=_DIRECT_ODM_ACTIVE_RUN_STATUSES,
            )
        )
        > 0
    )


def build_dagster_schedules(jobs_by_name: Mapping[str, Any]) -> list[Any]:
    """Build schedules against already-defined name-addressable jobs.

    Args:
        jobs_by_name: Asset jobs keyed by the names used by schedule decorators.

    Returns:
        Nightly report schedules followed by the guarded direct-ODM schedule.
    """

    @schedule(
        cron_schedule="0 4 * * *",
        job=jobs_by_name["operator_review_table_job"],
        execution_timezone="UTC",
        default_status=DefaultScheduleStatus.RUNNING,
    )
    def operator_review_table_schedule(_context) -> RunRequest:
        """Refresh the full unsorted intake report and review table nightly."""
        return RunRequest(run_config=_unsorted_media_review_table_run_config())

    @schedule(
        cron_schedule="0 3 * * *",
        job=jobs_by_name["standalone_sorted_media_metadata_report_job"],
        execution_timezone="UTC",
        default_status=DefaultScheduleStatus.RUNNING,
    )
    def standalone_sorted_media_metadata_schedule(_context) -> RunRequest:
        """Refresh the full sorted-media metadata report nightly in the cluster."""
        return RunRequest(run_config=_sorted_media_metadata_run_config())

    @schedule(
        cron_schedule="*/10 * * * *",
        job=jobs_by_name["map_direct_odm_batch_job"],
        execution_timezone="UTC",
        default_status=DefaultScheduleStatus.RUNNING,
    )
    def map_direct_odm_batch_schedule(
        context: ScheduleEvaluationContext,
    ) -> RunRequest | SkipReason:
        """Advance an already approved backlog without creating unapproved work."""
        if _direct_odm_batch_has_active_run(context.instance):
            return SkipReason("A previous direct-ODM batch run is still active.")
        if not approval_manifest_exists(_DIRECT_ODM_BATCH_DEFAULTS["approval_manifest_path"]):
            return SkipReason("Awaiting an explicit direct-ODM approval manifest.")
        return RunRequest(
            run_config=_map_direct_odm_batch_run_config(
                create_approval=False,
                store_kind="live",
                submit=True,
            )
        )

    return [
        operator_review_table_schedule,
        standalone_sorted_media_metadata_schedule,
        map_direct_odm_batch_schedule,
    ]


__all__ = ["build_dagster_schedules"]
