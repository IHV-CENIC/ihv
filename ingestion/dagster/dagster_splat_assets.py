"""Materialize same-day 3DGS discovery and worker contracts in the ingestion graph."""

from __future__ import annotations

import os
import json
from pathlib import Path
from typing import Any

from dagster import (  # type: ignore[import-not-found]
    AssetKey,
    Field,
    MetadataValue,
    Noneable,
    Output,
    asset,
)

from ingestion.dagster.dagster_artifact_config import dagster_artifact_root_default
from ingestion.dagster.dagster_artifact_io import (
    join_artifact_uri,
    read_json_report,
    read_json_reports,
    write_json_report,
)
from ingestion.workflows.splat_capture_planning import build_splat_capture_plan
from ingestion.workflows.splat_drone_grouping import resolve_reviewed_drone_groupings
from ingestion.workflows.splat_workflow import (
    build_splat_combination_requests,
    build_splat_reconstruction_requests,
)

# Full sorted inventories exceed 600 MB before JSON decoding. Keep this budget job-scoped.
SPLAT_WORKFLOW_K8S_TAGS = {
    "dagster-k8s/config": json.dumps(
        {
            "container_config": {
                "resources": {
                    "requests": {"cpu": "2", "memory": "8Gi"},
                    "limits": {"cpu": "2", "memory": "16Gi"},
                }
            }
        },
        sort_keys=True,
    )
}


def history_report_path() -> str:
    """Return the sorted inventory used to discover the initial historical trials."""
    return os.environ.get(
        "MAP_SPLAT_HISTORY_REPORT_PATH",
        str(dagster_artifact_root_default("reports", "sorted-media-metadata-report.json")),
    )


def _output(context, name, report) -> Output:
    """Persist each run under an isolated local or S3 output root."""
    root = context.run.tags.get("splat/output-root") or dagster_artifact_root_default("splat")
    path = join_artifact_uri(root, context.run.run_id, name + ".json")
    write_json_report(path, report)
    return Output(
        {"output_path": str(path), "summary": report["summary"]},
        metadata={
            "output_path": MetadataValue.path(str(path)),
            "summary": MetadataValue.json(report["summary"]),
            "execution_status": "scaffold_only",
        },
    )


@asset(
    group_name="splat_workflow",
    deps=[
        AssetKey("map_ingestion_04_derivative_planning"),
        AssetKey("standalone_sorted_media_metadata_report"),
    ],
    config_schema={"report_paths": Field([str], default_value=[history_report_path()])},
    description="Discover same-day video pairs from incoming and historical capture reports.",
)
def map_splat_01_discovery(context) -> Any:
    """Read complete inventories and write candidate evidence without GPU work."""
    paths = list(context.op_execution_context.op_config["report_paths"])
    if not paths:
        raise ValueError("At least one capture report is required")
    plan = build_splat_capture_plan(read_json_reports(paths))
    plan["input_report_paths"] = paths
    yield _output(context, "discovery", plan)


@asset(
    group_name="splat_workflow",
    config_schema={
        "backend": Field(str, default_value="splatfacto"),
        "max_frames_per_video": Field(Noneable(int), default_value=None),
        "drone_grouping_report_path": Field(str, default_value=""),
        "drone_flight_registry_path": Field(
            str,
            default_value=str(
                Path(__file__).resolve().parents[1]
                / "config/reviewed_splat_drone_flights.json"
            ),
        ),
    },
    description="Plan source baselines and shared-frame reconstructions with explicit holds.",
)
def map_splat_02_reconstruction(context, map_splat_01_discovery: dict[str, Any]) -> Any:
    """Write requests for qualified workers without submitting compute jobs."""
    plan = read_json_report(map_splat_01_discovery["output_path"])
    config = context.op_execution_context.op_config
    grouping_path = config["drone_grouping_report_path"]
    grouping = read_json_report(grouping_path) if grouping_path else {}
    registry_path = config["drone_flight_registry_path"]
    reviewed = resolve_reviewed_drone_groupings(
        plan, read_json_report(registry_path) if registry_path else {}
    )
    report = build_splat_reconstruction_requests(
        plan,
        backend=config["backend"],
        max_frames_per_video=config["max_frames_per_video"],
        drone_groupings=[*reviewed["groups"], *grouping.get("groups", [])],
        drone_grouping_policy=grouping.get("policy"),
    )
    report["drone_grouping_report_path"] = grouping_path
    report["drone_flight_registry_path"] = registry_path
    report["reviewed_flight_findings"] = reviewed["findings"]
    report["discovery_path"] = map_splat_01_discovery["output_path"]
    yield _output(context, "reconstruction", report)


@asset(
    group_name="splat_workflow",
    description="Plan overlap alignment and combination. Withhold unverified products.",
)
def map_splat_03_combination(context, map_splat_02_reconstruction: dict[str, Any]) -> Any:
    """Require verified source splats and alignment before a future merge worker runs."""
    reconstruction = read_json_report(map_splat_02_reconstruction["output_path"])
    plan = read_json_report(reconstruction["discovery_path"])
    yield _output(
        context, "combination", build_splat_combination_requests(plan, reconstruction)
    )


SPLAT_WORKFLOW_ASSETS = (
    map_splat_01_discovery,
    map_splat_02_reconstruction,
    map_splat_03_combination,
)

__all__ = ["SPLAT_WORKFLOW_ASSETS", "SPLAT_WORKFLOW_K8S_TAGS", "history_report_path"]
