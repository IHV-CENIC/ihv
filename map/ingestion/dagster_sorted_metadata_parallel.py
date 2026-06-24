"""Parallel Dagster job for sorted-media metadata extraction."""

from __future__ import annotations

import hashlib
import re
from typing import Any

from dagster import (  # type: ignore[import-not-found]
    AssetMaterialization,
    DynamicOut,
    DynamicOutput,
    MetadataValue,
    Out,
    Output,
    job,
    multiprocess_executor,
    op,
)

from map.ingestion.dagster_asset_payloads import sorted_metadata_options
from map.ingestion.dagster_config import SORTED_MEDIA_METADATA_REPORT_DEFAULTS
from map.ingestion.dagster_operator_schemas import SORTED_MEDIA_METADATA_CONFIG_SCHEMA
from map.ingestion.dagster_previews import sorted_media_metadata_preview
from map.ingestion.dagster_report_writers import (
    ArtifactLocation,
    join_artifact_uri,
    publish_local_artifacts_to_s3,
    read_json_reports,
    write_configured_report,
    write_json_report,
)
from map.ingestion.dagster_run_config import sorted_media_metadata_run_config
from map.ingestion.metadata_report import (
    build_sorted_media_metadata_report_for_set,
    discover_sorted_media_metadata_sets,
    merge_sorted_media_metadata_reports,
)
from map.ingestion.sorted_media_tag_mismatches import (
    write_sorted_media_tag_mismatch_reports,
)

try:
    from dagster_k8s import k8s_job_executor  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - local Dagster-only installs are optional.
    k8s_job_executor = multiprocess_executor


@op(
    config_schema=SORTED_MEDIA_METADATA_CONFIG_SCHEMA,
    out=DynamicOut(str),
)
def sorted_metadata_set_paths(context) -> Any:
    """Emit one dynamic output for each sorted-media set parent path."""

    config = _sorted_metadata_config(context.op_config)
    set_paths = discover_sorted_media_metadata_sets(sorted_metadata_options(config))
    context.log.info("Discovered %s sorted media sets", len(set_paths))
    for relative_set_path in set_paths:
        yield DynamicOutput(
            relative_set_path,
            mapping_key=_mapping_key(relative_set_path),
        )


@op(
    config_schema=SORTED_MEDIA_METADATA_CONFIG_SCHEMA,
    out=Out(str),
)
def sorted_metadata_extract_set(context, relative_set_path: str) -> str:
    """Extract metadata for one sorted-media set and write a partial report."""

    config = _sorted_metadata_config(context.op_config)
    report = build_sorted_media_metadata_report_for_set(
        relative_set_path,
        sorted_metadata_options(config),
    )
    output_path = _partial_report_path(config, context.run_id, relative_set_path)
    write_json_report(output_path, report)
    context.log.info(
        "Wrote sorted metadata partial for %s to %s",
        relative_set_path,
        output_path,
    )
    return str(output_path)


@op(
    config_schema=SORTED_MEDIA_METADATA_CONFIG_SCHEMA,
    out=Out(dict),
)
def sorted_metadata_merge_sets(context, partial_report_paths: list[str]) -> Any:
    """Merge per-set partial reports and write the standard sorted metadata report."""

    config = _sorted_metadata_config(context.op_config)
    partial_reports = read_json_reports(sorted(partial_report_paths))
    report = merge_sorted_media_metadata_reports(
        partial_reports,
        sorted_metadata_options(config),
    )
    output_path, report = write_configured_report(config, "output_path", report)
    tag_mismatch_paths = write_sorted_media_tag_mismatch_reports(
        report,
        output_path.with_name("sorted-media-tag-mismatches"),
    )
    published_artifacts = publish_local_artifacts_to_s3(
        {
            "sorted_metadata": output_path,
            "tag_mismatch_json": tag_mismatch_paths["json"],
            "tag_mismatch_csv": tag_mismatch_paths["csv"],
            "tag_mismatch_markdown": tag_mismatch_paths["md"],
        },
        config.get("final_report_root"),
    )
    tag_mismatch_report = report.get("set_validation") or {}
    summary = dict(report.get("summary") or {})
    materialization_metadata = {
        "output_path": MetadataValue.path(str(output_path)),
        "partial_report_count": MetadataValue.int(len(partial_reports)),
        "summary": MetadataValue.json(summary),
        "tag_mismatch_json_path": MetadataValue.path(str(tag_mismatch_paths["json"])),
        "tag_mismatch_csv_path": MetadataValue.path(str(tag_mismatch_paths["csv"])),
        "tag_mismatch_markdown_path": MetadataValue.path(str(tag_mismatch_paths["md"])),
        "tag_mismatch_count": MetadataValue.int(
            int(tag_mismatch_report.get("review_needed_set_count") or 0)
        ),
        "preview": MetadataValue.md(sorted_media_metadata_preview(report)),
    }
    if published_artifacts:
        materialization_metadata["s3_reports"] = MetadataValue.json(published_artifacts)
    yield AssetMaterialization(
        asset_key="standalone_sorted_media_metadata_report",
        metadata=materialization_metadata,
    )
    yield Output(
        report,
        metadata=materialization_metadata,
    )


@job(
    executor_def=k8s_job_executor,
    config=sorted_media_metadata_run_config(),
)
def standalone_sorted_media_metadata_report_job() -> None:
    """Refresh sorted metadata by processing each set in its own step pod."""

    partial_reports = sorted_metadata_set_paths().map(sorted_metadata_extract_set)
    sorted_metadata_merge_sets(partial_reports.collect())


def _sorted_metadata_config(op_config: dict[str, Any]) -> dict[str, Any]:
    """Return sorted metadata config merged with environment-backed defaults."""

    return {**SORTED_MEDIA_METADATA_REPORT_DEFAULTS, **dict(op_config)}


def _partial_report_path(
    config: dict[str, Any],
    run_id: str,
    relative_set_path: str,
) -> ArtifactLocation:
    """Return the artifact path for one per-set partial report."""

    return join_artifact_uri(
        str(config["partial_output_root"]),
        run_id,
        f"{_mapping_key(relative_set_path)}.json",
    )


def _mapping_key(relative_set_path: str) -> str:
    """Return a stable Dagster dynamic mapping key for a sorted set path."""

    slug = re.sub(r"[^A-Za-z0-9_]+", "_", relative_set_path.strip("/")).strip("_")
    digest = hashlib.sha1(relative_set_path.encode("utf-8")).hexdigest()[:10]
    return f"set_{slug[:80]}_{digest}"


__all__ = [
    "standalone_sorted_media_metadata_report_job",
    "sorted_metadata_extract_set",
    "sorted_metadata_merge_sets",
    "sorted_metadata_set_paths",
]
