"""Standalone cluster-smoke Dagster assets for map ingestion.

The module exposes only the cluster-smoke asset declaration; smoke execution, previews, config,
and upstream asset dependencies remain private implementation details.
"""

from __future__ import annotations

from typing import Any

from ingestion.dagster.config.operational_config import (
    MAP_CLUSTER_SMOKE_DEFAULTS as _MAP_CLUSTER_SMOKE_DEFAULTS,
)
from ingestion.dagster.review.operator_review_assets import (
    operator_review_table as _operator_review_table,
)
from ingestion.dagster.review.operator_review_assets import (
    operator_review_unsorted_intake as _operator_review_unsorted_intake,
)
from ingestion.dagster.standalone.cluster_smoke import (
    cluster_smoke_result as _cluster_smoke_result,
)
from ingestion.dagster.standalone.cluster_smoke_payloads import (
    cluster_smoke_preview as _cluster_smoke_preview,
)
from ingestion.dagster.standalone.sorted_assets import (
    standalone_sorted_media_registration as _standalone_sorted_media_registration,
)

from dagster import MetadataValue, Output, asset  # type: ignore[import-not-found]


@asset(
    group_name="standalone_smoke",
    description="STANDALONE: bounded non-destructive cluster smoke summary.",
    deps=[
        _operator_review_unsorted_intake,
        _operator_review_table,
        _standalone_sorted_media_registration,
    ],
)
def standalone_cluster_smoke_summary() -> Any:
    """Summarize a bounded non-destructive in-cluster ingestion smoke run."""

    result = _cluster_smoke_result(_MAP_CLUSTER_SMOKE_DEFAULTS)
    summary = result["summary"]
    paths = result["paths"]
    yield Output(
        summary,
        metadata={
            "summary": MetadataValue.json(summary),
            "preview": MetadataValue.md(_cluster_smoke_preview(summary)),
            "unsorted_report_path": MetadataValue.path(paths["unsorted_report_path"]),
            "review_table_path": MetadataValue.path(paths["review_table_path"]),
            "copy_report_path": MetadataValue.path(paths["copy_report_path"]),
            "sorted_catalog_root": MetadataValue.path(paths["sorted_catalog_root"]),
        },
    )


__all__ = ["standalone_cluster_smoke_summary"]
