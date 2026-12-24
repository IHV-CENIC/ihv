"""Compose optional Dagster definitions for map ingestion.

The module combines direct asset-job, schedule, and sensor owners into the ``defs`` bundle and
exposes only that bundle plus ``load_definitions``. Dagster symbols, asset declarations, and
assembly helpers remain private implementation dependencies.
"""

from __future__ import annotations

from typing import Any

from ingestion.dagster.review.actions import (
    operator_review_actions as _operator_review_actions,
)
from ingestion.dagster.sorted.mismatch_corrections import (
    operator_sorted_mismatch_corrections as _operator_sorted_mismatch_corrections,
)

try:
    from dagster import (  # type: ignore[import-not-found]
        Definitions as _Definitions,
    )
    from dagster import (
        asset as _asset,
    )
except ImportError:  # pragma: no cover - exercised by callers when Dagster is absent.
    _Definitions = None
    _asset = None


if _asset is not None:
    from ingestion.dagster.dagster_report_queue import (
        build_media_report_queue_sensor as _build_media_report_queue_sensor,
        build_media_report_retry_sensor as _build_media_report_retry_sensor,
        REPORT_JOBS as _REPORT_JOBS,
    )
    from ingestion.dagster.direct_odm.batch_assets import (
        DIRECT_ODM_BATCH_ASSETS as _DIRECT_ODM_BATCH_ASSETS,
    )
    from ingestion.dagster.direct_odm.review_backfill import (
        ORTHOPHOTO_REVIEW_BACKFILL_ASSETS as _ORTHOPHOTO_REVIEW_BACKFILL_ASSETS,
    )
    from ingestion.dagster.direct_odm.reflectance_assets import (
        REFLECTANCE_ASSETS as _REFLECTANCE_ASSETS,
    )
    from ingestion.dagster.jobs.asset_jobs import (
        build_dagster_asset_jobs as _build_dagster_asset_jobs,
    )
    from ingestion.dagster.jobs.schedules import (
        build_dagster_schedules as _build_dagster_schedules,
    )
    from ingestion.dagster.production.assets import (
        PRODUCTION_PIPELINE_ASSETS as _PRODUCTION_PIPELINE_ASSETS,
    )
    from ingestion.dagster.sorted.extractor_assets import (
        SORTED_EXTRACTOR_ASSETS as _SORTED_EXTRACTOR_ASSETS,
    )
    from ingestion.dagster.sorted.odm_assets import (
        SORTED_ODM_PIPELINE_ASSETS as _SORTED_ODM_PIPELINE_ASSETS,
    )
    from ingestion.dagster.splat.assets import (
        SPLAT_WORKFLOW_ASSETS as _SPLAT_WORKFLOW_ASSETS,
    )
    from ingestion.dagster.splat.sensors import (
        build_splat_sensors as _build_splat_sensors,
    )
    from ingestion.dagster.standalone.assets import (
        STANDALONE_DAGSTER_ASSET_SET as _STANDALONE_DAGSTER_ASSET_SET,
    )
    from ingestion.dagster.standalone.assets import (
        STANDALONE_DAGSTER_ASSETS as _STANDALONE_DAGSTER_ASSETS,
    )
    from ingestion.dagster.upload_watcher.sensor import (
        build_unified_upload_watcher_sensor as _build_unified_upload_watcher_sensor,
    )

    _dagster_asset_jobs = _build_dagster_asset_jobs(
        operator_review_actions=_operator_review_actions,
        operator_sorted_mismatch_corrections=_operator_sorted_mismatch_corrections,
        standalone_assets=_STANDALONE_DAGSTER_ASSET_SET,
        production_pipeline_assets=_PRODUCTION_PIPELINE_ASSETS,
        sorted_odm_pipeline_assets=_SORTED_ODM_PIPELINE_ASSETS,
        sorted_extractor_assets=_SORTED_EXTRACTOR_ASSETS,
        direct_odm_batch_assets=_DIRECT_ODM_BATCH_ASSETS,
        splat_workflow_assets=_SPLAT_WORKFLOW_ASSETS,
        orthophoto_review_backfill_assets=_ORTHOPHOTO_REVIEW_BACKFILL_ASSETS,
        reflectance_assets=_REFLECTANCE_ASSETS,
    )
    _dagster_schedules = _build_dagster_schedules(_dagster_asset_jobs.by_name)

    defs = _Definitions(
        assets=[
            *_STANDALONE_DAGSTER_ASSETS,
            *_PRODUCTION_PIPELINE_ASSETS,
            *_SORTED_ODM_PIPELINE_ASSETS,
            *_SORTED_EXTRACTOR_ASSETS,
            *_DIRECT_ODM_BATCH_ASSETS,
            *_ORTHOPHOTO_REVIEW_BACKFILL_ASSETS,
            *_REFLECTANCE_ASSETS,
            *_SPLAT_WORKFLOW_ASSETS,
            _operator_review_actions,
            _operator_sorted_mismatch_corrections,
        ],
        jobs=_dagster_asset_jobs.jobs,
        schedules=_dagster_schedules,
        sensors=[
            *_build_splat_sensors(_dagster_asset_jobs.by_name["map_splat_workflow_job"]),
            _build_media_report_queue_sensor(),
            _build_media_report_retry_sensor(
                [_dagster_asset_jobs.by_name[name] for name in sorted(_REPORT_JOBS)]
            ),
            _build_unified_upload_watcher_sensor(
                _dagster_asset_jobs.by_name["map_ingestion_production_pipeline_job"]
            ),
        ],
    )
else:
    defs = None


def load_definitions() -> Any:
    """Return Dagster definitions or raise a clear install error.

    Returns:
        Dagster definitions bundle for the map ingestion assets.

    Raises:
        RuntimeError: If Dagster is not installed in the current environment.
    """

    if defs is None:
        raise RuntimeError(
            "Dagster is not installed. Install requirements.txt to load definitions."
        )
    return defs


__all__ = ["defs", "load_definitions"]
