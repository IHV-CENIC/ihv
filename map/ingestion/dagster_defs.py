"""Optional Dagster definitions for map ingestion.

The module exposes the assembled ``defs`` bundle and its ``load_definitions`` entrypoint;
Dagster symbols, asset declarations, and assembly helpers remain private implementation
dependencies.
"""

from __future__ import annotations

from typing import Any

from map.ingestion.dagster_review_actions import (
    operator_review_actions as _operator_review_actions,
)
from map.ingestion.dagster_sorted_mismatch_corrections import (
    operator_sorted_mismatch_corrections as _operator_sorted_mismatch_corrections,
)

try:
    from dagster import (  # type: ignore[import-not-found]
        Definitions as _Definitions,
        asset as _asset,
    )
except ImportError:  # pragma: no cover - exercised by callers when Dagster is absent.
    _Definitions = None
    _asset = None


if _asset is not None:
    from map.ingestion.dagster_jobs import (
        build_dagster_job_definitions as _build_dagster_job_definitions,
    )
    from map.ingestion.dagster_production_assets import (
        PRODUCTION_PIPELINE_ASSETS as _PRODUCTION_PIPELINE_ASSETS,
    )
    from map.ingestion.dagster_direct_odm_batch_assets import (
        DIRECT_ODM_BATCH_ASSETS as _DIRECT_ODM_BATCH_ASSETS,
    )
    from map.ingestion.dagster_sorted_odm_assets import (
        SORTED_ODM_PIPELINE_ASSETS as _SORTED_ODM_PIPELINE_ASSETS,
    )
    from map.ingestion.dagster_sorted_extractor_assets import (
        SORTED_EXTRACTOR_ASSETS as _SORTED_EXTRACTOR_ASSETS,
    )
    from map.ingestion.dagster_standalone_assets import (
        STANDALONE_DAGSTER_ASSET_SET as _STANDALONE_DAGSTER_ASSET_SET,
        STANDALONE_DAGSTER_ASSETS as _STANDALONE_DAGSTER_ASSETS,
    )

    _dagster_jobs = _build_dagster_job_definitions(
        operator_review_actions=_operator_review_actions,
        operator_sorted_mismatch_corrections=_operator_sorted_mismatch_corrections,
        standalone_assets=_STANDALONE_DAGSTER_ASSET_SET,
        production_pipeline_assets=_PRODUCTION_PIPELINE_ASSETS,
        sorted_odm_pipeline_assets=_SORTED_ODM_PIPELINE_ASSETS,
        sorted_extractor_assets=_SORTED_EXTRACTOR_ASSETS,
        direct_odm_batch_assets=_DIRECT_ODM_BATCH_ASSETS,
    )

    defs = _Definitions(
        assets=[
            *_STANDALONE_DAGSTER_ASSETS,
            *_PRODUCTION_PIPELINE_ASSETS,
            *_SORTED_ODM_PIPELINE_ASSETS,
            *_SORTED_EXTRACTOR_ASSETS,
            *_DIRECT_ODM_BATCH_ASSETS,
            _operator_review_actions,
            _operator_sorted_mismatch_corrections,
        ],
        jobs=_dagster_jobs.jobs,
        schedules=_dagster_jobs.schedules,
        sensors=_dagster_jobs.sensors,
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
