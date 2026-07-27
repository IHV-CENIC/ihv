"""CLI-equivalent ingestion commands for the map dataset pipeline."""

from __future__ import annotations

import argparse
import json
from typing import Any

import map.ingestion.boundaries as _boundaries
import map.ingestion.catalog_backends as _catalog_backends
import map.ingestion.cli_parser as _cli_parser
import map.ingestion.cli_report_commands as _cli_report_commands
import map.ingestion.pipeline as _pipeline
import map.ingestion.s3_scanner as _s3_scanner
import map.ingestion.sorted_media_registration as _sorted_media_registration
import map.ingestion.sensors as _sensors


def run_with_args(args: argparse.Namespace) -> dict[str, Any]:
    """Run the selected ingestion command and return a JSON-serializable result.

    Args:
        args: Parsed command-line arguments from :func:`build_parser`.

    Returns:
        A JSON-serializable result payload for the selected ingestion subcommand.

    Raises:
        ValueError: If ``args.command`` names an unsupported subcommand.
    """

    if args.command == "scaleodm-submit":
        return _cli_report_commands.run_scaleodm_submit_command(args)
    if args.command == "i360-stitch-jobs":
        return _cli_report_commands.run_i360_stitch_jobs_command(args)

    if args.command == "load-boundaries":
        store = _catalog_backends.live_catalog_store_from_settings(
            store_kind=args.store_kind,
        )
        records = _boundaries.boundary_records_from_source(
            args.source,
            boundary_type=args.boundary_type,
        )
        paths = [store.save_boundary(record) for record in records]
        return {
            "boundary_count": len(records),
            "boundary_type": args.boundary_type,
            "source": args.source,
            "paths": paths,
        }
    if args.command == "load-sensors":
        store = _catalog_backends.live_catalog_store_from_settings(
            store_kind=args.store_kind,
        )
        records = _sensors.sensor_records_from_csv(
            args.source,
            influx_source=args.influx_device_source,
        )
        paths = [store.save_sensor(record) for record in records]
        return {
            "sensor_count": len(records),
            "source": args.source,
            "influx_device_source": args.influx_device_source,
            "paths": paths,
        }

    store = _catalog_backends.catalog_store_from_settings(
        store_kind=args.store_kind,
        store_root=args.store_root,
    )
    if args.command == "register":
        record = _pipeline.register_dataset(_pipeline.load_metadata(args.metadata_json), store)
        return record.to_dict()
    if args.command == "assets":
        return _pipeline.attach_asset(
            store,
            args.dataset_id,
            asset_uri=args.asset_uri,
            role=args.role,
            asset_id=args.asset_id,
        )
    if args.command == "process":
        return _pipeline.process_dataset(
            store,
            args.dataset_id,
            product_name=args.product_name,
            asset_uri=args.asset_uri,
        )
    if args.command == "publish":
        return _pipeline.publish_dataset(store, args.dataset_id).to_dict()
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
        return _pipeline.search_datasets(
            store,
            {field: value for field, value in query.items() if value is not None},
        )
    if args.command == "scan-s3":
        return _s3_scanner.scan_sorted_media(
            args.s3_uri,
            endpoint_url=args.endpoint_url,
            sample_limit=args.sample_limit,
        ).to_dict(set_limit=args.set_limit)
    if args.command == "ingest-sorted-s3":
        return _sorted_media_registration.register_sorted_media_scan(
            store,
            uri=args.s3_uri,
            endpoint_url=args.endpoint_url,
            max_sets=args.max_sets,
            sample_limit=args.sample_limit,
        )
    if args.command == "metadata-report":
        return _cli_report_commands.run_metadata_report_command(args)
    if args.command == "unsorted-intake":
        return _cli_report_commands.run_unsorted_intake_command(args)
    if args.command == "spatial-classify":
        return _cli_report_commands.run_spatial_classify_command(args)
    if args.command == "asset-organize":
        return _cli_report_commands.run_asset_organize_command(args)
    if args.command == "derivative-plan":
        return _cli_report_commands.run_derivative_plan_command(args)
    if args.command == "storage-locations":
        return _cli_report_commands.run_storage_locations_command(args)
    if args.command == "stac-register":
        return _cli_report_commands.run_stac_register_command(args, store)
    if args.command == "publish-report":
        return _cli_report_commands.run_publish_report_command(args, store)
    if args.command == "sorting-approval-plan":
        return _cli_report_commands.run_sorting_approval_command(args)
    raise ValueError(f"unknown command: {args.command}")


def main(argv: list[str] | None = None) -> int:
    """Run the command-line interface.

    Args:
        argv: Optional explicit argument list to parse instead of ``sys.argv``.

    Returns:
        Process exit code for the CLI invocation.
    """

    args = _cli_parser.build_parser().parse_args(argv)
    result = run_with_args(args)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["main", "run_with_args"]
