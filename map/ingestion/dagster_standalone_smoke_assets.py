"""Standalone cluster-smoke Dagster assets for map ingestion."""

from __future__ import annotations

from typing import Any

from dagster import MetadataValue, Output, asset  # type: ignore[import-not-found]

from map.ingestion.dagster_cluster_smoke import cluster_smoke_result
from map.ingestion.dagster_cluster_smoke_payloads import cluster_smoke_preview
from map.ingestion.dagster_operational_config import MAP_CLUSTER_SMOKE_DEFAULTS
from map.ingestion.dagster_operator_review_assets import (
    operator_review_table,
    operator_review_unsorted_intake,
)
from map.ingestion.dagster_standalone_sorted_assets import (
    standalone_sorted_media_registration,
)


@asset(
    group_name="standalone_smoke",
    description="STANDALONE: bounded non-destructive cluster smoke summary.",
    deps=[
        operator_review_unsorted_intake,
        operator_review_table,
        standalone_sorted_media_registration,
    ],
)
def standalone_cluster_smoke_summary() -> Any:
    """Summarize a bounded non-destructive in-cluster ingestion smoke run."""

    result = cluster_smoke_result(MAP_CLUSTER_SMOKE_DEFAULTS)
    summary = result["summary"]
    paths = result["paths"]
    yield Output(
        summary,
        metadata={
            "summary": MetadataValue.json(summary),
            "preview": MetadataValue.md(cluster_smoke_preview(summary)),
            "unsorted_report_path": MetadataValue.path(paths["unsorted_report_path"]),
            "review_table_path": MetadataValue.path(paths["review_table_path"]),
            "copy_report_path": MetadataValue.path(paths["copy_report_path"]),
            "sorted_catalog_root": MetadataValue.path(paths["sorted_catalog_root"]),
        },
    )


__all__ = ["standalone_cluster_smoke_summary"]
