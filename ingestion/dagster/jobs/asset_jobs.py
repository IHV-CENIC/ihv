"""Construct the named Dagster asset jobs used by map ingestion."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Mapping, Sequence

from ingestion.dagster.config.run_config import (
    map_cluster_smoke_run_config as _map_cluster_smoke_run_config,
)
from ingestion.dagster.config.run_config import (
    map_validation_reports_run_config as _map_validation_reports_run_config,
)
from ingestion.dagster.direct_odm.batch_config import (
    map_direct_odm_batch_run_config as _map_direct_odm_batch_run_config,
)
from ingestion.dagster.direct_odm.rerun_jobs import (
    map_direct_odm_promote_job as _map_direct_odm_promote_job,
    map_direct_odm_requeue_publication_job as _map_direct_odm_requeue_publication_job,
)
from ingestion.dagster.direct_odm.rerun_jobs import (
    map_direct_odm_rerun_job as _map_direct_odm_rerun_job,
)
from ingestion.dagster.direct_odm.rerun_jobs import (
    map_direct_odm_retry_job as _map_direct_odm_retry_job,
)
from ingestion.dagster.direct_odm.review_backfill import (
    orthophoto_review_backfill_run_config as _orthophoto_review_backfill_run_config,
)
from ingestion.dagster.direct_odm.run_tags import DIRECT_ODM_RUN_TAGS as _DIRECT_ODM_RUN_TAGS
from ingestion.dagster.direct_odm.run_tags import (
    ORTHOPHOTO_REVIEW_RUN_TAGS as _ORTHOPHOTO_REVIEW_RUN_TAGS,
)
from ingestion.dagster.direct_odm.visual_review_job import (
    map_orthophoto_visual_review_job as _map_orthophoto_visual_review_job,
)
from ingestion.dagster.direct_odm.reflectance_assets import (
    REFLECTANCE_SCALE_RUN_K8S_TAGS as _REFLECTANCE_SCALE_RUN_K8S_TAGS,
)
from ingestion.dagster.direct_odm.reflectance_assets import (
    REFLECTANCE_VERIFY_RUN_K8S_TAGS as _REFLECTANCE_VERIFY_RUN_K8S_TAGS,
)
from ingestion.dagster.production.config import (
    map_production_ingestion_run_config as _map_production_ingestion_run_config,
)
from ingestion.dagster.sorted.extractor_config import (
    map_sorted_extractor_run_config as _map_sorted_extractor_run_config,
)
from ingestion.dagster.sorted.extractor_resources import (
    sorted_extractor_k8s_tags as _sorted_extractor_k8s_tags,
)
from ingestion.dagster.sorted.metadata_parallel import (
    standalone_sorted_media_metadata_report_job as _standalone_sorted_media_job,
)
from ingestion.dagster.sorted.odm_config import (
    map_sorted_odm_pipeline_run_config as _map_sorted_odm_pipeline_run_config,
)
from ingestion.dagster.splat.assets import (
    SPLAT_WORKFLOW_K8S_TAGS as _SPLAT_WORKFLOW_K8S_TAGS,
)
from ingestion.dagster.unsorted.intake_parallel import (
    operator_review_table_job as _operator_review_table_job,
)

from dagster import AssetSelection, define_asset_job  # type: ignore[import-not-found]

if TYPE_CHECKING:
    from ingestion.dagster.standalone.assets import StandaloneDagsterAssetSet


@dataclass(frozen=True)
class DagsterAssetJobs:
    """Carry ordered jobs plus their name-addressable schedule dependencies.

    Attributes:
        jobs: Asset jobs in the stable order exposed by the definitions bundle.
        by_name: The same jobs keyed by their Dagster job names.
    """

    jobs: list[Any]
    by_name: Mapping[str, Any]


@dataclass(frozen=True)
class _DagsterAssetJobSpec:
    """Describe one selected asset job and its optional execution policy."""

    name: str
    assets: Sequence[Any]
    config_factory: Callable[[], Any] | None = None
    tags: Mapping[str, str] | None = None


def _define_selected_asset_job(spec: _DagsterAssetJobSpec) -> Any:
    """Define one Dagster job from an asset-selection specification."""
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


def build_dagster_asset_jobs(
    *,
    operator_review_actions: Any,
    operator_sorted_mismatch_corrections: Any,
    standalone_assets: StandaloneDagsterAssetSet,
    production_pipeline_assets: Sequence[Any],
    sorted_odm_pipeline_assets: Sequence[Any],
    sorted_extractor_assets: Sequence[Any],
    direct_odm_batch_assets: Sequence[Any],
    splat_workflow_assets: Sequence[Any] = (),
    orthophoto_review_backfill_assets: Sequence[Any] = (),
    reflectance_assets: Sequence[Any] = (),
) -> DagsterAssetJobs:
    """Build every named map-ingestion asset job in stable display order.

    Args:
        operator_review_actions: Review-action asset for its operator job.
        operator_sorted_mismatch_corrections: Sorted-correction asset for its operator job.
        standalone_assets: Grouped standalone validation and smoke assets.
        production_pipeline_assets: Ordered production-pipeline assets.
        sorted_odm_pipeline_assets: Selected-set ODM-to-COG-to-STAC assets.
        sorted_extractor_assets: Selected-set source extraction assets.
        direct_odm_batch_assets: Approved direct-ODM backlog assets.
        splat_workflow_assets: Same-day video discovery and 3DGS worker contracts.
        orthophoto_review_backfill_assets: The hourly backfill of orthophoto reviews.
        reflectance_assets: The reflectance scale asset, then the reflectance check asset.

    Returns:
        Ordered and name-addressable Dagster asset jobs.
    """
    job_specs = (
        _DagsterAssetJobSpec("operator_review_actions_job", (operator_review_actions,)),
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
            _DIRECT_ODM_RUN_TAGS,
        ),
        _DagsterAssetJobSpec(
            "map_orthophoto_review_backfill_job",
            orthophoto_review_backfill_assets,
            _orthophoto_review_backfill_run_config,
            _ORTHOPHOTO_REVIEW_RUN_TAGS,
        ),
        _DagsterAssetJobSpec(
            "map_splat_workflow_job", splat_workflow_assets, tags=_SPLAT_WORKFLOW_K8S_TAGS
        ),
        _DagsterAssetJobSpec(
            "map_reflectance_scale_job",
            tuple(reflectance_assets[:1]),
            tags=_REFLECTANCE_SCALE_RUN_K8S_TAGS,
        ),
        _DagsterAssetJobSpec(
            "map_reflectance_verify_job",
            tuple(reflectance_assets[1:2]),
            tags=_REFLECTANCE_VERIFY_RUN_K8S_TAGS,
        ),
    )
    by_name = {spec.name: _define_selected_asset_job(spec) for spec in job_specs}
    by_name["operator_review_table_job"] = _operator_review_table_job
    by_name["standalone_sorted_media_metadata_report_job"] = _standalone_sorted_media_job
    by_name["map_direct_odm_rerun_job"] = _map_direct_odm_rerun_job
    by_name["map_direct_odm_retry_job"] = _map_direct_odm_retry_job
    by_name["map_direct_odm_promote_job"] = _map_direct_odm_promote_job
    by_name["map_direct_odm_requeue_publication_job"] = _map_direct_odm_requeue_publication_job
    by_name["map_orthophoto_visual_review_job"] = _map_orthophoto_visual_review_job
    job_order = (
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
        "map_orthophoto_review_backfill_job",
        "map_orthophoto_visual_review_job",
        "map_direct_odm_rerun_job",
        "map_direct_odm_retry_job",
        "map_direct_odm_promote_job",
        "map_direct_odm_requeue_publication_job",
        "map_reflectance_scale_job",
        "map_reflectance_verify_job",
        "map_splat_workflow_job",
    )
    return DagsterAssetJobs(
        jobs=[by_name[name] for name in job_order],
        by_name=by_name,
    )


__all__ = ["DagsterAssetJobs", "build_dagster_asset_jobs"]
