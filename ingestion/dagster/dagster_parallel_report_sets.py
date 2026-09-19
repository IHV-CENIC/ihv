"""Share Dagster per-set discovery and partial-report persistence mechanics."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Mapping
from typing import Any
import os

from ingestion.capture_gallery import publish_report_gallery as _publish_report_gallery

from dagster import DynamicOutput  # type: ignore[import-not-found]

from ingestion.dagster.dagster_artifact_io import write_json_report as _write_json_report
from ingestion.dagster.dagster_report_writers import (
    partial_report_artifact_path as _partial_report_artifact_path,
    set_mapping_key as _set_mapping_key,
)


def emit_report_set_paths(
    context: Any,
    coordination_token: str,
    *,
    config_from_op: Callable[[dict[str, Any]], dict[str, Any]],
    options_from_config: Callable[[Mapping[str, Any]], Any],
    discover_sets: Callable[[Any], Iterable[str]],
    media_kind: str,
) -> Iterator[DynamicOutput]:
    """Emit dynamic outputs for one report workflow's discovered media sets.

    Args:
        context: Dagster operation context providing config and logging.
        coordination_token: Upstream inventory-lock dependency.
        config_from_op: Workflow-specific config/default merger.
        options_from_config: Workflow-specific typed-options builder.
        discover_sets: Workflow-specific set discovery callback.
        media_kind: Human-readable media label used in the discovery log.

    Yields:
        One stable-keyed dynamic output per discovered relative set path.
    """

    del coordination_token
    config = config_from_op(context.op_config)
    set_paths = list(discover_sets(options_from_config(config)))
    context.log.info("Discovered %s %s sets", len(set_paths), media_kind)
    for relative_set_path in set_paths:
        yield DynamicOutput(
            relative_set_path,
            mapping_key=_set_mapping_key(relative_set_path),
        )


def extract_report_set(
    context: Any,
    relative_set_path: str,
    *,
    config_from_op: Callable[[dict[str, Any]], dict[str, Any]],
    options_from_config: Callable[[Mapping[str, Any]], Any],
    build_report: Callable[[str, Any], Mapping[str, Any]],
    partial_label: str,
    gallery_state: str | None = None,
) -> str:
    """Build and persist one workflow-specific per-set report.

    Args:
        context: Dagster operation context providing config, run identity, and logging.
        relative_set_path: Relative source path for the dynamic set.
        config_from_op: Workflow-specific config/default merger.
        options_from_config: Workflow-specific typed-options builder.
        build_report: Workflow-specific per-set report callback.
        partial_label: Human-readable report label used in the completion log.
        gallery_state: Capture inventory state to publish after metadata persistence.

    Returns:
        Local path or S3 URI for the persisted partial report.
    """

    config = config_from_op(context.op_config)
    report = build_report(relative_set_path, options_from_config(config))
    output_path = _partial_report_artifact_path(
        config["partial_output_root"],
        context.run_id,
        relative_set_path,
    )
    _write_json_report(output_path, report)
    if gallery_state:
        _publish_report_gallery(
            report,
            gallery_state,
            boundary_source=config.get("boundary_source"),
            observed_at=report_run_observed_at(context),
        )
    context.log.info(
        "Wrote %s partial for %s to %s",
        partial_label,
        relative_set_path,
        output_path,
    )
    return str(output_path)


__all__ = ["emit_report_set_paths", "extract_report_set"]


def report_run_observed_at(context: Any) -> str | None:
    """Use the run creation time as the shared inventory generation for all its steps."""
    if not os.environ.get("MAP_CAPTURE_GALLERY_URI"):
        return None
    record = context.instance.get_run_record_by_id(context.run_id)
    if record is None:
        raise ValueError("Capture gallery requires the metadata run record")
    return record.create_timestamp.isoformat()
