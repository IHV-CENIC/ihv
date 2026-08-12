"""Dagster output helpers for the map production ingestion pipeline.

The module owns the exported production output helpers; guidance, pipeline, and stage-output
primitives remain private implementation dependencies.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from dagster import MetadataValue, Output  # type: ignore[import-not-found]

from map.ingestion.dagster_guidance import (
    production_pipeline_sequence_markdown as _production_pipeline_sequence_markdown,
    production_stage_preview as _production_stage_preview,
)
from map.ingestion.dagster_production_results import (
    PRODUCTION_STAGE_REPORT_PATH_KEYS as _PRODUCTION_STAGE_REPORT_PATH_KEYS,
)
from map.ingestion.dagster_production_sequence import (
    production_pipeline_stage as _production_pipeline_stage,
)
from map.ingestion.dagster_stage_outputs import report_stage_output as _report_stage_output


def production_pipeline_metadata(asset_name: str) -> dict[str, Any]:
    """Return materialization metadata that identifies a production pipeline stage."""

    return {
        "pipeline_stage": MetadataValue.json(_production_pipeline_stage(asset_name)),
        "pipeline_sequence": MetadataValue.md(_production_pipeline_sequence_markdown()),
    }


def production_stage_metadata(
    asset_name: str,
    output: Mapping[str, Any],
    report: Mapping[str, Any],
) -> dict[str, Any]:
    """Return common output metadata for production pipeline report stages."""

    return {
        "output_path": MetadataValue.path(str(output["output_path"])),
        "summary": MetadataValue.json(dict(report.get("summary") or {})),
        "preview": MetadataValue.md(_production_stage_preview(asset_name, output)),
        **production_pipeline_metadata(asset_name),
    }


def production_stage_output(
    asset_name: str,
    path: Path,
    report: dict[str, Any],
    *,
    output_extra: dict[str, Any] | None = None,
    metadata_extra: dict[str, Any] | None = None,
) -> Output:
    """Return a Dagster output for a production report stage."""

    output = {**_report_stage_output(path, report), **(output_extra or {})}
    metadata = {
        **production_stage_metadata(asset_name, output, report),
        **(metadata_extra or {}),
    }
    return Output(output, metadata=metadata)


def production_stage_report_path_metadata(
    paths: Mapping[str, Any],
) -> dict[str, Any]:
    """Return Dagster path metadata for final production report outputs."""

    return {
        path_key: MetadataValue.path(str(paths[path_key]))
        for path_key in _PRODUCTION_STAGE_REPORT_PATH_KEYS
    }


__all__ = [
    "production_pipeline_metadata",
    "production_stage_report_path_metadata",
    "production_stage_metadata",
    "production_stage_output",
]
