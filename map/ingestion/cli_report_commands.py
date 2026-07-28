"""Report-oriented command handlers for the map-ingestion CLI."""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from map.ingestion.asset_organizer import build_asset_organization_report
from map.ingestion.derivative_generator import build_derivative_generation_report
from map.ingestion.i360_stitch_manifest import write_i360_stitch_kubernetes_list
from map.ingestion.i360_stitch_runner import run_i360_stitch_jobs
from map.ingestion.metadata_report import build_sorted_media_metadata_report
from map.ingestion.metadata_report_options import MetadataReportOptions
from map.ingestion.publish_service import apply_publish_report_from_path
from map.ingestion.spatial_classifier import build_spatial_classification_report
from map.ingestion.stac_registrar import register_report_stac_items_from_path
from map.ingestion.storage_locations import build_storage_location_report
from map.ingestion.sorting_approval import write_sorting_approval_workflow
from map.ingestion.scaleodm_submission import write_scaleodm_submission_report
from map.ingestion.unsorted_intake import (
    UnsortedIntakeOptions,
    build_unsorted_media_intake_report,
)
from scripts.json_helpers import write_json


def run_metadata_report_command(args: argparse.Namespace) -> dict[str, Any]:
    """Run the sorted metadata-report CLI command."""

    return _summary_report_command_result(
        args,
        lambda: build_sorted_media_metadata_report(_metadata_report_options(args)),
    )


def run_unsorted_intake_command(args: argparse.Namespace) -> dict[str, Any]:
    """Run the unsorted-intake CLI command."""

    return _summary_report_command_result(
        args,
        lambda: build_unsorted_media_intake_report(_unsorted_intake_options(args)),
    )


def run_spatial_classify_command(args: argparse.Namespace) -> dict[str, Any]:
    """Run the spatial-classify CLI command."""

    return _summary_report_command_result(
        args,
        lambda: build_spatial_classification_report(
            args.report,
            boundary_source=args.block_kml_dir,
            sorted_prefix=args.sorted_prefix,
        ),
    )


def run_asset_organize_command(args: argparse.Namespace) -> dict[str, Any]:
    """Run the asset-organize CLI command."""

    return _summary_report_command_result(
        args,
        lambda: build_asset_organization_report(args.report, root=args.root),
    )


def run_derivative_plan_command(args: argparse.Namespace) -> dict[str, Any]:
    """Run the derivative-plan CLI command."""

    return _summary_report_command_result(
        args,
        lambda: build_derivative_generation_report(args.report),
    )


def run_scaleodm_submit_command(args: argparse.Namespace) -> dict[str, Any]:
    """Plan or submit planned OpenDroneMap derivative jobs to ScaleODM."""

    report = write_scaleodm_submission_report(
        args.report,
        args.output,
        apply=args.apply,
        scaleodm_url=args.scaleodm_url,
    )
    if report["summary"]["scaleodm_execution"]["failed_count"]:
        raise RuntimeError(
            "one or more ScaleODM submissions failed; inspect the output report"
        )
    return {
        "output": args.output,
        "summary": report["summary"],
    }


def run_i360_stitch_jobs_command(args: argparse.Namespace) -> dict[str, Any]:
    """Write Kubernetes Jobs for planned I360 Media SDK stitch derivatives."""

    if not args.process_image:
        raise ValueError("--process-image or MAP_I360_STITCH_IMAGE is required")
    result = write_i360_stitch_kubernetes_list(
        args.report,
        args.output,
        batch_id=args.batch_id,
        process_image=args.process_image,
        transfer_node=args.transfer_node,
        scratch_claim=args.scratch_claim,
    )
    if args.apply:
        manifest = json.loads(Path(args.output).read_text(encoding="utf-8"))
        result["execution"] = run_i360_stitch_jobs(
            manifest,
            kubectl_binary=args.kubectl,
            wait_timeout=args.wait_timeout,
        )
    return result


def run_storage_locations_command(args: argparse.Namespace) -> dict[str, Any]:
    """Run the storage-locations CLI command."""

    return _json_payload_command_result(
        args,
        lambda: build_storage_location_report(args.report),
    )


def run_stac_register_command(
    args: argparse.Namespace,
    store: Any,
) -> dict[str, Any]:
    """Run the stac-register CLI command."""

    return _json_payload_command_result(
        args,
        lambda: register_report_stac_items_from_path(
            args.report,
            store,
            max_sets=args.max_sets,
        ),
    )


def run_publish_report_command(
    args: argparse.Namespace,
    store: Any,
) -> dict[str, Any]:
    """Run the publish-report CLI command."""

    return _json_payload_command_result(
        args,
        lambda: apply_publish_report_from_path(
            args.report,
            store,
            dataset_ids=args.dataset_id,
            catalog_only=args.catalog_only,
        ),
    )


def run_sorting_approval_command(args: argparse.Namespace) -> dict[str, Any]:
    """Run the sorting-approval-plan CLI command."""

    return write_sorting_approval_workflow(
        args.report,
        args.output,
        args.rollback_output,
        approved_set_ids=args.approve_set_id,
        approved_by=args.approved_by,
    )


def _metadata_report_options(args: argparse.Namespace) -> MetadataReportOptions:
    """Build sorted metadata report options from CLI arguments."""

    return MetadataReportOptions(
        uri=args.s3_uri,
        endpoint_url=args.endpoint_url,
        max_sidecar_bytes=args.max_sidecar_bytes,
        parse_sidecar_content=not args.no_sidecar_content,
        block_kml_dir=args.block_kml_dir,
        parse_embedded_gps_content=args.parse_embedded_gps,
        max_embedded_gps_files_per_set=args.max_embedded_gps_files_per_set,
        max_embedded_gps_sets=args.max_embedded_gps_sets,
        max_embedded_gps_media_bytes=args.max_embedded_gps_media_bytes,
        embedded_gps_max_points=args.embedded_gps_max_points,
        embedded_gps_sample_every=args.embedded_gps_sample_every,
        skip_embedded_gps_when_sidecar_points=(not args.extract_embedded_gps_with_sidecars),
        embedded_gps_cache_root=args.embedded_gps_cache_root,
        set_report_cache_root=args.set_report_cache_root,
        record_extractor_outputs=args.record_extractor_outputs,
        extractor_local_root=args.extractor_local_root,
        max_extractor_output_bytes=args.max_extractor_output_bytes,
    )


def _unsorted_intake_options(args: argparse.Namespace) -> UnsortedIntakeOptions:
    """Build unsorted intake report options from CLI arguments."""

    return UnsortedIntakeOptions(
        uri=args.s3_uri,
        endpoint_url=args.endpoint_url,
        sorted_prefix=args.sorted_prefix,
        sample_limit=args.sample_limit,
        max_sets=args.max_sets,
        max_sidecar_bytes=args.max_sidecar_bytes,
        parse_sidecar_content=args.parse_sidecar_content,
        block_kml_dir=args.block_kml_dir,
        parse_embedded_gps_content=args.parse_embedded_gps,
        max_embedded_gps_files_per_set=args.max_embedded_gps_files_per_set,
        max_embedded_gps_sets=args.max_embedded_gps_sets,
        max_embedded_gps_media_bytes=args.max_embedded_gps_media_bytes,
        embedded_gps_max_points=args.embedded_gps_max_points,
        processed_copy_report_path=args.processed_copy_report_path,
        record_extractor_outputs=args.record_extractor_outputs,
        extractor_local_root=args.extractor_local_root,
        max_extractor_output_bytes=args.max_extractor_output_bytes,
    )


def _summary_report_command_result(
    args: argparse.Namespace,
    build_report: Callable[[], dict[str, Any]],
) -> dict[str, Any]:
    """Build a summary report command payload and apply CLI output behavior."""

    return _report_cli_result(build_report(), args.output)


def _json_payload_command_result(
    args: argparse.Namespace,
    build_payload: Callable[[], dict[str, Any]],
) -> dict[str, Any]:
    """Build a JSON command payload and apply optional output-file behavior."""

    return _json_output_result(build_payload(), args.output)


def _report_cli_result(report: dict[str, Any], output: str | None) -> dict[str, Any]:
    """Return a report summary or write the full report to a CLI output path."""

    if output:
        return _json_output_result(report, output)
    return {"summary": report["summary"], "source": report["source"]}


def _json_output_result(payload: dict[str, Any], output: str | None) -> dict[str, Any]:
    """Return a payload directly or write it to a CLI output path."""

    if not output:
        return payload
    path = Path(output)
    write_json(path, payload, create_parents=True, sort_keys=True)
    return {"output": str(path), "summary": payload["summary"]}


__all__ = [
    "run_asset_organize_command",
    "run_derivative_plan_command",
    "run_i360_stitch_jobs_command",
    "run_metadata_report_command",
    "run_publish_report_command",
    "run_sorting_approval_command",
    "run_scaleodm_submit_command",
    "run_spatial_classify_command",
    "run_stac_register_command",
    "run_storage_locations_command",
    "run_unsorted_intake_command",
]
