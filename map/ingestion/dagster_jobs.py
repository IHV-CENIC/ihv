"""Dagster job and schedule definitions for map ingestion assets.

The module owns the assembled job and schedule definitions; run-config factories and
prebuilt jobs remain private dependencies of that assembly.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Mapping, Sequence

from dagster import (  # type: ignore[import-not-found]
    AssetSelection,
    DagsterRunStatus,
    DefaultScheduleStatus,
    RunRequest,
    RunsFilter,
    ScheduleEvaluationContext,
    SkipReason,
    define_asset_job,
    schedule,
)
from map.ingestion.dagster_direct_odm_batch_config import (
    DIRECT_ODM_BATCH_DEFAULTS as _DIRECT_ODM_BATCH_DEFAULTS,
)
from map.ingestion.dagster_direct_odm_batch_run_config import (
    map_direct_odm_batch_run_config as _map_direct_odm_batch_run_config,
)

from map.ingestion.dagster_production_run_config import (
    map_production_ingestion_run_config as _map_production_ingestion_run_config,
)
from map.ingestion.dagster_sorted_odm_run_config import (
    map_sorted_odm_pipeline_run_config as _map_sorted_odm_pipeline_run_config,
)
from map.ingestion.dagster_sorted_extractor_run_config import (
    map_sorted_extractor_run_config as _map_sorted_extractor_run_config,
)
from map.ingestion.dagster_sorted_extractor_resources import (
    sorted_extractor_k8s_tags as _sorted_extractor_k8s_tags,
)
from map.ingestion.dagster_run_config import (
    map_cluster_smoke_run_config as _map_cluster_smoke_run_config,
    map_validation_reports_run_config as _map_validation_reports_run_config,
    sorted_media_metadata_run_config as _sorted_media_metadata_run_config,
    unsorted_media_review_table_run_config as _unsorted_media_review_table_run_config,
)
from map.ingestion.dagster_sorted_metadata_parallel import (
    standalone_sorted_media_metadata_report_job as _standalone_sorted_media_job,
)
from map.ingestion.dagster_unsorted_intake_parallel import (
    operator_review_table_job as _operator_review_table_job,
)
from map.ingestion.dagster_upload_watcher_sensor import (
    build_unified_upload_watcher_sensor as _build_unified_upload_watcher_sensor,
)

if TYPE_CHECKING:
    from map.ingestion.dagster_standalone_assets import StandaloneDagsterAssetSet


@dataclass(frozen=True)
class DagsterJobDefinitions:
    """Map ingestion Dagster jobs and schedules."""

    jobs: list[Any]
    schedules: list[Any]
    sensors: list[Any] = field(default_factory=list)


@dataclass(frozen=True)
class _DagsterAssetJobSpec:
    """Dagster asset-job wiring for one named job."""

    name: str
    assets: Sequence[Any]
    config_factory: Callable[[], Any] | None = None
    tags: Mapping[str, str] | None = None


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


def _define_selected_asset_job(
    spec: _DagsterAssetJobSpec,
) -> Any:
    """Define a Dagster asset job from a named asset selection."""

    kwargs: dict[str, Any] = {}
    if spec.config_factory is not None:
        kwargs["config"] = spec.config_factory()
    if spec.tags is not None:
        kwargs["tags"] = spec.tags
    return define_asset_job(
        name=spec.name,
        selection=AssetSelection.assets(*spec.assets),
        **kwargs,
    )


def _define_selected_asset_jobs(
    specs: Sequence[_DagsterAssetJobSpec],
) -> dict[str, Any]:
    """Define Dagster asset jobs keyed by their configured job name."""

    return {spec.name: _define_selected_asset_job(spec) for spec in specs}


def build_dagster_job_definitions(
    *,
    operator_review_actions: Any,
    operator_sorted_mismatch_corrections: Any,
    standalone_assets: StandaloneDagsterAssetSet,
    production_pipeline_assets: Sequence[Any],
    sorted_odm_pipeline_assets: Sequence[Any],
    sorted_extractor_assets: Sequence[Any],
    direct_odm_batch_assets: Sequence[Any],
) -> DagsterJobDefinitions:
    """Build map-ingestion Dagster jobs and schedules for the definitions bundle.

    Args:
        operator_review_actions: Review-action asset definition included in the
            operator review action job.
        operator_sorted_mismatch_corrections: Sorted correction asset definition
            included in the operator sorted-mismatch correction job.
        standalone_assets: Grouped standalone asset definitions used by
            standalone jobs and schedules.
        production_pipeline_assets: Ordered production-pipeline asset
            definitions included in the production job.
        sorted_odm_pipeline_assets: Ordered assets for one selected sorted M3M
            set's ODM-to-COG-to-STAC pipeline.
        sorted_extractor_assets: Asset for source-only extraction of one selected sorted set.
        direct_odm_batch_assets: Asset that advances the approved direct-ODM backlog.

    Returns:
        Dagster job and schedule definitions for the map-ingestion repository.
    """

    job_specs = (
        _DagsterAssetJobSpec(
            "operator_review_actions_job",
            (operator_review_actions,),
        ),
        _DagsterAssetJobSpec(
            "operator_sorted_mismatch_corrections_job",
            (operator_sorted_mismatch_corrections,),
        ),
        _DagsterAssetJobSpec(
            "standalone_validation_reports_job",
            standalone_assets.validation_reports_job_assets(),
            _map_validation_reports_run_config,
        ),
        _DagsterAssetJobSpec(
            "standalone_cluster_smoke_job",
            standalone_assets.cluster_smoke_job_assets(),
            _map_cluster_smoke_run_config,
        ),
        _DagsterAssetJobSpec(
            "map_ingestion_production_pipeline_job",
            production_pipeline_assets,
            _map_production_ingestion_run_config,
        ),
        _DagsterAssetJobSpec(
            "map_sorted_odm_pipeline_job",
            sorted_odm_pipeline_assets,
            _map_sorted_odm_pipeline_run_config,
        ),
        _DagsterAssetJobSpec(
            "map_sorted_extractor_job",
            sorted_extractor_assets,
            _map_sorted_extractor_run_config,
            _sorted_extractor_k8s_tags(),
        ),
        _DagsterAssetJobSpec(
            "map_direct_odm_batch_job",
            direct_odm_batch_assets,
            _map_direct_odm_batch_run_config,
        ),
    )
    jobs_by_name = _define_selected_asset_jobs(job_specs)
    jobs_by_name["operator_review_table_job"] = _operator_review_table_job
    jobs_by_name["standalone_sorted_media_metadata_report_job"] = _standalone_sorted_media_job
    job_order = [
        "operator_review_table_job",
        "operator_review_actions_job",
        "operator_sorted_mismatch_corrections_job",
        "standalone_sorted_media_metadata_report_job",
        "standalone_validation_reports_job",
        "standalone_cluster_smoke_job",
        "map_ingestion_production_pipeline_job",
        "map_sorted_odm_pipeline_job",
        "map_sorted_extractor_job",
        "map_direct_odm_batch_job",
    ]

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

        manifest = Path(_DIRECT_ODM_BATCH_DEFAULTS["approval_manifest_path"])
        if not manifest.exists():
            return SkipReason("Awaiting an explicit direct-ODM approval manifest.")
        if _direct_odm_batch_has_active_run(context.instance):
            return SkipReason("A previous direct-ODM batch run is still active.")
        return RunRequest(
            run_config=_map_direct_odm_batch_run_config(
                create_approval=False,
                store_kind="live",
                submit=True,
            )
        )

    return DagsterJobDefinitions(
        jobs=[jobs_by_name[name] for name in job_order],
        schedules=[
            operator_review_table_schedule,
            standalone_sorted_media_metadata_schedule,
            map_direct_odm_batch_schedule,
        ],
        sensors=[
            _build_unified_upload_watcher_sensor(
                jobs_by_name["map_ingestion_production_pipeline_job"]
            )
        ],
    )


__all__ = [
    "DagsterJobDefinitions",
    "build_dagster_job_definitions",
]
