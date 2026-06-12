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
from map.ingestion.metadata_report import (
    MetadataReportOptions,
    build_sorted_media_metadata_report,
)
from map.ingestion.s3_scanner import DEFAULT_SORTED_MEDIA_URI, scan_sorted_media
from map.ingestion.sorting_approval import write_sorting_approval_workflow
from map.ingestion.store import CatalogStore
from map.ingestion.unsorted_intake import (
    DEFAULT_UNSORTED_MEDIA_URI,
    UnsortedIntakeOptions,
    build_unsorted_media_intake_report,
)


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
    unsorted_intake.add_argument("--output")

    sorting_approval = subcommands.add_parser(
        "sorting-approval-plan",
        help="Create approval and rollback manifests from an unsorted intake report.",
    )
    sorting_approval.add_argument("--report", required=True)
    sorting_approval.add_argument("--output", required=True)
    sorting_approval.add_argument("--rollback-output", required=True)
    sorting_approval.add_argument("--approve-set-id", action="append", default=[])
    sorting_approval.add_argument("--approved-by")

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

    store = _catalog_store(args)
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
        )
        report = build_sorted_media_metadata_report(options)
        if args.output:
            path = Path(args.output)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(report, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            return {"output": str(path), "summary": report["summary"]}
        return {"summary": report["summary"], "source": report["source"]}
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
            )
        )
        if args.output:
            path = Path(args.output)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(report, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            return {"output": str(path), "summary": report["summary"]}
        return {"summary": report["summary"], "source": report["source"]}
    if args.command == "sorting-approval-plan":
        return write_sorting_approval_workflow(
            args.report,
            args.output,
            args.rollback_output,
            approved_set_ids=args.approve_set_id,
            approved_by=args.approved_by,
        )
    raise ValueError(f"unknown command: {args.command}")


def _catalog_store(args: argparse.Namespace) -> Any:
    if args.store_kind == "live":
        from map.ingestion.live_catalog import LiveCatalogStore

        store = LiveCatalogStore.from_env()
        store.initialize()
        return store
    return CatalogStore.from_path(Path(args.store_root))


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
