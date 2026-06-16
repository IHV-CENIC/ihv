"""CLI-equivalent ingestion commands for the map dataset pipeline."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from map.ingestion.pipeline import (
    attach_asset,
    load_metadata,
    process_dataset,
    publish_dataset,
    register_dataset,
    register_sorted_media_scan,
    search_datasets,
)
from map.ingestion.asset_organizer import build_asset_organization_report
from map.ingestion.boundaries import (
    DEFAULT_BOUNDARY_SOURCE,
    DEFAULT_BOUNDARY_TYPE,
    boundary_records_from_source,
)
from map.ingestion.derivative_generator import build_derivative_generation_report
from map.ingestion.metadata_report import (
    MetadataReportOptions,
    build_sorted_media_metadata_report,
)
from map.ingestion.prefixes import DEFAULT_ROOT
from map.ingestion.publish_service import apply_publish_report_from_path
from map.ingestion.s3_scanner import DEFAULT_SORTED_MEDIA_URI, scan_sorted_media
from map.ingestion.sensors import DEFAULT_SENSOR_SOURCE, sensor_records_from_csv
from map.ingestion.spatial_classifier import build_spatial_classification_report
from map.ingestion.storage_locations import build_storage_location_report
from map.ingestion.stac_registrar import register_report_stac_items_from_path
from map.ingestion.sorting_approval import write_sorting_approval_workflow
from map.ingestion.store import catalog_store_from_settings
from map.ingestion.unsorted_intake import (
    DEFAULT_SORTED_PREFIX,
    DEFAULT_UNSORTED_MEDIA_URI,
    UnsortedIntakeOptions,
    build_unsorted_media_intake_report,
)
from scripts.json_helpers import write_json


def build_parser() -> argparse.ArgumentParser:
    """Build the map ingestion CLI parser.

    Returns:
        The fully configured argument parser for the local ingestion commands.
    """

    parser = argparse.ArgumentParser(
        description="Register, process, and publish map datasets."
    )
    parser.add_argument(
        "--store-root",
        default="map/.local-ingestion",
        help="Local catalog root used until S3/PostGIS/pgSTAC clients are wired in.",
    )
    parser.add_argument(
        "--store-kind",
        choices=("local", "live"),
        default="local",
        help="Catalog backend: local JSON files or live PostGIS/pgSTAC from env.",
    )
    subcommands = parser.add_subparsers(dest="command", required=True)

    register = subcommands.add_parser("register", help="Register dataset metadata.")
    register.add_argument("metadata_json", help="Path to a dataset metadata JSON file.")

    assets = subcommands.add_parser("assets", help="Attach an asset URI to a dataset.")
    assets.add_argument("dataset_id")
    assets.add_argument("asset_uri")
    assets.add_argument("--role", default="source")
    assets.add_argument("--asset-id")

    process = subcommands.add_parser("process", help="Record a processed product.")
    process.add_argument("dataset_id")
    process.add_argument("product_name")
    process.add_argument("--asset-uri")

    publish = subcommands.add_parser("publish", help="Publish a dataset.")
    publish.add_argument("dataset_id")

    search = subcommands.add_parser("search", help="Search the local STAC-like catalog.")
    search.add_argument("--start-time")
    search.add_argument("--end-time")
    search.add_argument(
        "--bbox",
        nargs=4,
        type=float,
        metavar=("MINX", "MINY", "MAXX", "MAXY"),
    )
    search.add_argument("--block-id")
    search.add_argument("--asset-class")
    search.add_argument("--modality")
    search.add_argument("--source")
    search.add_argument("--scale")
    search.add_argument("--processing-state")

    scan_s3 = subcommands.add_parser("scan-s3", help="Scan sorted media objects in S3.")
    scan_s3.add_argument("--s3-uri", default=DEFAULT_SORTED_MEDIA_URI)
    scan_s3.add_argument("--endpoint-url")
    scan_s3.add_argument("--sample-limit", type=int, default=5)
    scan_s3.add_argument("--set-limit", type=int, default=25)

    ingest_sorted = subcommands.add_parser(
        "ingest-sorted-s3",
        help="Scan, classify, parse, and register sorted S3 media sets.",
    )
    ingest_sorted.add_argument("--s3-uri", default=DEFAULT_SORTED_MEDIA_URI)
    ingest_sorted.add_argument("--endpoint-url")
    ingest_sorted.add_argument("--sample-limit", type=int, default=25)
    ingest_sorted.add_argument("--max-sets", type=int)

    metadata_report = subcommands.add_parser(
        "metadata-report",
        help="Create a fresh all-file metadata report from sorted S3 media.",
    )
    metadata_report.add_argument("--s3-uri", default=DEFAULT_SORTED_MEDIA_URI)
    metadata_report.add_argument("--endpoint-url")
    metadata_report.add_argument("--output")
    metadata_report.add_argument("--max-sidecar-bytes", type=int, default=64_000)
    metadata_report.add_argument("--no-sidecar-content", action="store_true")
    metadata_report.add_argument("--record-extractor-outputs", action="store_true")
    metadata_report.add_argument("--extractor-local-root")
    metadata_report.add_argument("--max-extractor-output-bytes", type=int, default=64_000)

    unsorted_intake = subcommands.add_parser(
        "unsorted-intake",
        help="Scan unsorted S3 uploads and write sorting/tagging candidates.",
    )
    unsorted_intake.add_argument("--s3-uri", default=DEFAULT_UNSORTED_MEDIA_URI)
    unsorted_intake.add_argument("--endpoint-url")
    unsorted_intake.add_argument(
        "--sorted-prefix",
        default="IHV_UPLOAD/_sorted_data/BLOCKS",
    )
    unsorted_intake.add_argument("--sample-limit", type=int, default=25)
    unsorted_intake.add_argument("--max-sets", type=int)
    unsorted_intake.add_argument("--max-sidecar-bytes", type=int, default=64_000)
    unsorted_intake.add_argument("--parse-sidecar-content", action="store_true")
    unsorted_intake.add_argument("--block-kml-dir")
    unsorted_intake.add_argument("--parse-embedded-gps", action="store_true")
    unsorted_intake.add_argument("--max-embedded-gps-files-per-set", type=int, default=0)
    unsorted_intake.add_argument("--max-embedded-gps-sets", type=int, default=0)
    unsorted_intake.add_argument("--max-embedded-gps-media-bytes", type=int, default=0)
    unsorted_intake.add_argument("--embedded-gps-max-points", type=int, default=500)
    unsorted_intake.add_argument("--record-extractor-outputs", action="store_true")
    unsorted_intake.add_argument("--extractor-local-root")
    unsorted_intake.add_argument("--max-extractor-output-bytes", type=int, default=64_000)
    unsorted_intake.add_argument("--output")

    spatial_classify = subcommands.add_parser(
        "spatial-classify",
        help="Assign blocks and route IDs in an unsorted intake report from capture geometry.",
    )
    spatial_classify.add_argument("--report", required=True)
    spatial_classify.add_argument("--block-kml-dir", default=DEFAULT_BOUNDARY_SOURCE)
    spatial_classify.add_argument("--sorted-prefix", default=DEFAULT_SORTED_PREFIX)
    spatial_classify.add_argument("--output")

    asset_organize = subcommands.add_parser(
        "asset-organize",
        help="Rewrite ready intake candidates to the canonical IHV/SORTED layout.",
    )
    asset_organize.add_argument("--report", required=True)
    asset_organize.add_argument("--root", default=DEFAULT_ROOT)
    asset_organize.add_argument("--output")

    derivative_plan = subcommands.add_parser(
        "derivative-plan",
        help="Plan derivative products for ready organized intake candidates.",
    )
    derivative_plan.add_argument("--report", required=True)
    derivative_plan.add_argument("--output")

    storage_locations = subcommands.add_parser(
        "storage-locations",
        help="Locate raw, sorted, and processed storage paths in a prepared report.",
    )
    storage_locations.add_argument("--report", required=True)
    storage_locations.add_argument("--output")

    stac_register = subcommands.add_parser(
        "stac-register",
        help="Register ready report sets into the selected STAC catalog store.",
    )
    stac_register.add_argument("--report", required=True)
    stac_register.add_argument("--max-sets", type=int)
    stac_register.add_argument("--output")

    publish_report = subcommands.add_parser(
        "publish-report",
        help="Publish or keep catalog-only datasets from a registration report.",
    )
    publish_report.add_argument("--report", required=True)
    publish_report.add_argument("--dataset-id", action="append", default=[])
    publish_report.add_argument("--catalog-only", action="store_true")
    publish_report.add_argument("--output")

    sorting_approval = subcommands.add_parser(
        "sorting-approval-plan",
        help="Create approval and rollback manifests from an unsorted intake report.",
    )
    sorting_approval.add_argument("--report", required=True)
    sorting_approval.add_argument("--output", required=True)
    sorting_approval.add_argument("--rollback-output", required=True)
    sorting_approval.add_argument("--approve-set-id", action="append", default=[])
    sorting_approval.add_argument("--approved-by")

    load_boundaries = subcommands.add_parser(
        "load-boundaries",
        help="Load vineyard boundary polygons into the live PostGIS catalog.",
    )
    load_boundaries.add_argument("--source", default=DEFAULT_BOUNDARY_SOURCE)
    load_boundaries.add_argument("--boundary-type", default=DEFAULT_BOUNDARY_TYPE)

    load_sensors = subcommands.add_parser(
        "load-sensors",
        help="Load sensor point locations into the live PostGIS catalog.",
    )
    load_sensors.add_argument("--source", default=DEFAULT_SENSOR_SOURCE)

    return parser


def run_with_args(args: argparse.Namespace) -> dict[str, Any]:
    """Run the selected ingestion command and return a JSON-serializable result.

    Args:
        args: Parsed command-line arguments from :func:`build_parser`.

    Returns:
        A JSON-serializable result payload for the selected ingestion subcommand.

    Raises:
        ValueError: If ``args.command`` names an unsupported subcommand.
    """

    store = catalog_store_from_settings(
        store_kind=args.store_kind,
        store_root=args.store_root,
    )
    if args.command == "register":
        record = register_dataset(load_metadata(args.metadata_json), store)
        return record.to_dict()
    if args.command == "assets":
        return attach_asset(
            store,
            args.dataset_id,
            asset_uri=args.asset_uri,
            role=args.role,
            asset_id=args.asset_id,
        )
    if args.command == "process":
        return process_dataset(
            store,
            args.dataset_id,
            product_name=args.product_name,
            asset_uri=args.asset_uri,
        )
    if args.command == "publish":
        return publish_dataset(store, args.dataset_id).to_dict()
    if args.command == "search":
        query = {
            "start_time": args.start_time,
            "end_time": args.end_time,
            "bbox": args.bbox,
            "block_id": args.block_id,
            "asset_class": args.asset_class,
            "modality": args.modality,
            "source": args.source,
            "scale": args.scale,
            "processing_state": args.processing_state,
        }
        return search_datasets(
            store,
            {field: value for field, value in query.items() if value is not None},
        )
    if args.command == "scan-s3":
        return scan_sorted_media(
            args.s3_uri,
            endpoint_url=args.endpoint_url,
            sample_limit=args.sample_limit,
        ).to_dict(set_limit=args.set_limit)
    if args.command == "ingest-sorted-s3":
        return register_sorted_media_scan(
            store,
            uri=args.s3_uri,
            endpoint_url=args.endpoint_url,
            max_sets=args.max_sets,
            sample_limit=args.sample_limit,
        )
    if args.command == "metadata-report":
        options = MetadataReportOptions(
            uri=args.s3_uri,
            endpoint_url=args.endpoint_url,
            max_sidecar_bytes=args.max_sidecar_bytes,
            parse_sidecar_content=not args.no_sidecar_content,
            record_extractor_outputs=args.record_extractor_outputs,
            extractor_local_root=args.extractor_local_root,
            max_extractor_output_bytes=args.max_extractor_output_bytes,
        )
        report = build_sorted_media_metadata_report(options)
        return _report_cli_result(report, args.output)
    if args.command == "unsorted-intake":
        report = build_unsorted_media_intake_report(
            UnsortedIntakeOptions(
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
                record_extractor_outputs=args.record_extractor_outputs,
                extractor_local_root=args.extractor_local_root,
                max_extractor_output_bytes=args.max_extractor_output_bytes,
            )
        )
        return _report_cli_result(report, args.output)
    if args.command == "spatial-classify":
        report = build_spatial_classification_report(
            args.report,
            boundary_source=args.block_kml_dir,
            sorted_prefix=args.sorted_prefix,
        )
        return _report_cli_result(report, args.output)
    if args.command == "asset-organize":
        report = build_asset_organization_report(args.report, root=args.root)
        return _report_cli_result(report, args.output)
    if args.command == "derivative-plan":
        report = build_derivative_generation_report(args.report)
        return _report_cli_result(report, args.output)
    if args.command == "storage-locations":
        report = build_storage_location_report(args.report)
        return _json_output_result(report, args.output)
    if args.command == "stac-register":
        result = register_report_stac_items_from_path(
            args.report,
            store,
            max_sets=args.max_sets,
        )
        return _json_output_result(result, args.output)
    if args.command == "publish-report":
        result = apply_publish_report_from_path(
            args.report,
            store,
            dataset_ids=args.dataset_id,
            catalog_only=args.catalog_only,
        )
        return _json_output_result(result, args.output)
    if args.command == "sorting-approval-plan":
        return write_sorting_approval_workflow(
            args.report,
            args.output,
            args.rollback_output,
            approved_set_ids=args.approve_set_id,
            approved_by=args.approved_by,
        )
    if args.command == "load-boundaries":
        records = boundary_records_from_source(
            args.source,
            boundary_type=args.boundary_type,
        )
        if not hasattr(store, "save_boundary"):
            raise ValueError("load-boundaries requires --store-kind live")
        paths = [store.save_boundary(record) for record in records]
        return {
            "boundary_count": len(records),
            "boundary_type": args.boundary_type,
            "source": args.source,
            "paths": paths,
        }
    if args.command == "load-sensors":
        records = sensor_records_from_csv(args.source)
        if not hasattr(store, "save_sensor"):
            raise ValueError("load-sensors requires --store-kind live")
        paths = [store.save_sensor(record) for record in records]
        return {
            "sensor_count": len(records),
            "source": args.source,
            "paths": paths,
        }
    raise ValueError(f"unknown command: {args.command}")


def _report_cli_result(report: dict[str, Any], output: str | None) -> dict[str, Any]:
    if output:
        return _json_output_result(report, output)
    return {"summary": report["summary"], "source": report["source"]}


def _json_output_result(payload: dict[str, Any], output: str | None) -> dict[str, Any]:
    if not output:
        return payload
    path = Path(output)
    write_json(path, payload, create_parents=True, sort_keys=True)
    return {"output": str(path), "summary": payload["summary"]}


def main(argv: list[str] | None = None) -> int:
    """Run the command-line interface.

    Args:
        argv: Optional explicit argument list to parse instead of ``sys.argv``.

    Returns:
        Process exit code for the CLI invocation.
    """

    args = build_parser().parse_args(argv)
    result = run_with_args(args)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
