"""Materialize same-day 3DGS discovery and worker contracts in the ingestion graph."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from botocore.exceptions import ClientError
from psycopg2 import Error as PostgresError

from common.s3.client import is_missing_object_error
from gis.sensor_sheet.postgis import load_postgis_reference
from ingestion.dagster.config.artifact_config import dagster_artifact_root_default
from ingestion.storage.report_artifacts import (
    join_artifact_uri,
    read_json_report,
    read_json_reports,
    write_json_report,
)
from ingestion.storage.s3_clients import DEFAULT_PROFILE, s3_client
from ingestion.workflows.splat_capture_planning import build_splat_capture_plan
from ingestion.workflows.splat_colmap_recovery import run_colmap_phases
from ingestion.workflows.splat_drone_grouping import resolve_reviewed_drone_groupings
from ingestion.workflows.splat_publication import (
    APPROVED_SPLATS_REGISTRY,
    PUBLIC_S3_ENDPOINT,
    publish_approved_splats,
    read_approved_splats,
)
from ingestion.workflows.splat_route_binding import (
    SidecarReader,
    bind_route_intervals,
    sensors_by_block,
)
from ingestion.workflows.splat_workflow import (
    build_splat_combination_requests,
    build_splat_reconstruction_requests,
)
from k8s.runtime.k8s_service_account import KubernetesServiceAccountClient

from dagster import (  # type: ignore[import-not-found]
    AssetKey,
    Failure,
    Field,
    MetadataValue,
    Noneable,
    Output,
    asset,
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
            "execution_status": report.get("execution_status", "scaffold_only"),
        },
    )


def _route_sensors(context) -> dict[str, list[dict[str, Any]]] | None:
    """Read the sensors of each block, or None with a warning when PostGIS is unreadable."""
    try:
        return sensors_by_block(load_postgis_reference().sensors)
    except (RuntimeError, ValueError, OSError, PostgresError) as error:
        context.log.warning(f"Drone route intervals held: no sensor reference ({error})")
        return None


def _sidecar_reader() -> SidecarReader:
    """Read S3 objects through one client made at the first read. A missing object is None."""
    clients: list[Any] = []

    def read(bucket: str, key: str) -> bytes | None:
        if not clients:
            clients.append(s3_client(DEFAULT_PROFILE))
        try:
            return clients[0].get_object(Bucket=bucket, Key=key)["Body"].read()
        except ClientError as error:
            if is_missing_object_error(error):
                return None
            raise

    return read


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
        "prepared_colmap_plan_path": Field(str, default_value=""),
        "drone_flight_registry_path": Field(
            str,
            default_value=str(
                Path(__file__).resolve().parents[2]
                / "config/reviewed_splat_drone_flights.json"
            ),
        ),
    },
    description="Plan source baselines and shared-frame reconstructions with explicit holds.",
)
def map_splat_02_reconstruction(context, map_splat_01_discovery: dict[str, Any]) -> Any:
    """Plan the reconstruction requests and optionally execute one prepared plan."""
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
    if prepared_path := config["prepared_colmap_plan_path"]:
        prepared = read_json_report(prepared_path)
        eligible = next(
            (
                request
                for request in report["requests"]
                if request["request_id"] == prepared.get("request_id")
                and request["status"] == "awaiting_worker_qualification"
                and request["backend"] == "splatfacto"
            ),
            None,
        )
        if eligible is None:
            raise Failure("The prepared COLMAP plan must name an eligible Splatfacto request")
        root = context.run.tags.get("splat/output-root") or dagster_artifact_root_default(
            "splat"
        )
        receipt_root = join_artifact_uri(root, context.run.run_id, "colmap")

        def record(receipt):
            terminal = {"complete", "failed", "held"}
            suffix = "" if receipt["status"] in terminal else f".{receipt['status']}"
            path = join_artifact_uri(
                receipt_root, f"{receipt['stage']}-{receipt['attempt']}{suffix}.json"
            )
            write_json_report(path, receipt)
            context.log.info(
                f"COLMAP {receipt['stage']} attempt {receipt['attempt']}: "
                f"{receipt['status']} ({receipt.get('reason')}). Receipt at {path}"
            )

        try:
            result = run_colmap_phases(
                prepared, KubernetesServiceAccountClient.from_environment(), record
            )
        except (RuntimeError, OSError, ValueError) as error:
            raise Failure(
                f"COLMAP reconstruction failed for {eligible['request_id']}: {error}",
                metadata={"phase_receipts": MetadataValue.path(str(receipt_root))},
            ) from error
        eligible["colmap"] = {
            **result,
            "workspace_claim": prepared["workspace_claim"],
            "phase_receipts": str(receipt_root),
        }
        report["execution_status"] = "colmap_registration_screened"
        if patch := result.get("ground_patch"):
            # A held patch keeps its work under its root. The run ends without a failure.
            report["execution_status"] = f"colmap_ground_patch_{patch['status']}"
            if patch["status"] == "held":
                context.log.warning(
                    f"Ground patch {patch['patch_id']} held at {patch['phase']}. "
                    f"Its work is under {patch['root']}"
                )
    bind_route_intervals(
        report, read_sidecar=_sidecar_reader(), load_sensors=lambda: _route_sensors(context)
    )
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


@asset(
    group_name="splat_workflow",
    config_schema={
        "approvals_registry_path": Field(str, default_value=str(APPROVED_SPLATS_REGISTRY)),
        "bucket": Field(str, default_value="ihv-cenic"),
        "public_endpoint": Field(str, default_value=PUBLIC_S3_ENDPOINT),
    },
    description="Publish reviewed splat approvals. List each one after its public receipt.",
)
def map_splat_04_publication(context) -> Any:
    """Publish the reviewed registry and keep the report when an approval fails."""
    config = context.op_execution_context.op_config
    registry_path = config["approvals_registry_path"]
    report = publish_approved_splats(
        lambda: s3_client(DEFAULT_PROFILE),
        bucket=config["bucket"],
        public_endpoint=config["public_endpoint"],
        approvals=read_approved_splats(read_json_report(registry_path)),
    )
    report["approvals_registry_path"] = registry_path
    output = _output(context, "publication", report)
    if report["failed"]:
        summary = report["summary"]
        raise Failure(
            f"Publication failed for {summary['failed_count']} of "
            f"{summary['approval_count']} approved splats",
            metadata={"output_path": output.metadata["output_path"]},
        )
    yield output


SPLAT_WORKFLOW_ASSETS = (
    map_splat_01_discovery,
    map_splat_02_reconstruction,
    map_splat_03_combination,
    map_splat_04_publication,
)

__all__ = ["SPLAT_WORKFLOW_ASSETS", "SPLAT_WORKFLOW_K8S_TAGS", "history_report_path"]
