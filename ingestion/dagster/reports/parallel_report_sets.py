"""Bind discovery and extraction policy for each Dagster per-set report workflow."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from typing import Any

from ingestion.dagster.reports.writers import (
    partial_report_artifact_path as _partial_report_artifact_path,
)
from ingestion.dagster.reports.writers import (
    set_mapping_key as _set_mapping_key,
)
from ingestion.media.capture.gallery import publish_report_gallery as _publish_report_gallery
from ingestion.storage.report_artifacts import write_json_report as _write_json_report

from dagster import DynamicOutput  # type: ignore[import-not-found]


@dataclass(frozen=True, kw_only=True)
class ParallelReportWorkflow:
    """Bind one report's configuration, options and processing callbacks once.

    Attributes:
        config_from_op: Merge operation config with workflow defaults.
        options_from_config: Build the workflow's typed processing options.
        discover_sets: Discover physical set paths from those options.
        build_report: Extract one set with those options.
        media_kind: Label used by the discovery log.
        partial_label: Label used by the persisted-report log.
        gallery_state: Optional inventory state published after persistence.
    """

    config_from_op: Callable[[dict[str, Any]], dict[str, Any]]
    options_from_config: Callable[[Mapping[str, Any]], Any]
    discover_sets: Callable[[Any], Iterable[str]]
    build_report: Callable[[str, Any], Mapping[str, Any]]
    media_kind: str
    partial_label: str
    gallery_state: str | None = None

    def emit_set_paths(self, context: Any, coordination_token: str) -> Iterator[DynamicOutput]:
        """Emit ordered set paths with stable keys after the lock dependency.

        Args:
            context: Dagster operation context providing config and logging.
            coordination_token: Upstream inventory-lock dependency.

        Yields:
            One dynamic output per discovered relative set path.
        """
        del coordination_token
        config = self.config_from_op(context.op_config)
        set_paths = list(self.discover_sets(self.options_from_config(config)))
        context.log.info("Discovered %s %s sets", len(set_paths), self.media_kind)
        for relative_set_path in set_paths:
            yield DynamicOutput(
                relative_set_path,
                mapping_key=_set_mapping_key(relative_set_path),
            )

    def extract_set(self, context: Any, relative_set_path: str) -> str:
        """Persist one set report before publishing its optional gallery entry.

        Args:
            context: Dagster context providing config, run identity and logging.
            relative_set_path: Relative source path for the dynamic set.

        Returns:
            Local path or S3 URI of the persisted partial report. Callback,
            persistence and gallery errors propagate to the Dagster operation.
        """
        config = self.config_from_op(context.op_config)
        report = self.build_report(relative_set_path, self.options_from_config(config))
        output_path = _partial_report_artifact_path(
            config["partial_output_root"],
            context.run_id,
            relative_set_path,
        )
        _write_json_report(output_path, report)
        if self.gallery_state:
            _publish_report_gallery(
                report,
                self.gallery_state,
                boundary_source=config.get("boundary_source"),
                observed_at=report_run_observed_at(context),
            )
        context.log.info(
            "Wrote %s partial for %s to %s",
            self.partial_label,
            relative_set_path,
            output_path,
        )
        return str(output_path)


def report_run_observed_at(context: Any) -> str | None:
    """Use the run creation time as the shared inventory generation for all its steps."""
    if not os.environ.get("MAP_CAPTURE_GALLERY_URI"):
        return None
    record = context.instance.get_run_record_by_id(context.run_id)
    if record is None:
        raise ValueError("Capture gallery requires the metadata run record")
    return record.create_timestamp.isoformat()


__all__ = ["ParallelReportWorkflow", "report_run_observed_at"]
