"""CLI-equivalent ingestion commands for the map dataset pipeline."""

from __future__ import annotations

import argparse
import json
from typing import Any

from map.ingestion.boundaries import boundary_records_from_source
from map.ingestion.cli_report_commands import (
    run_asset_organize_command,
    run_derivative_plan_command,
    run_metadata_report_command,
    run_publish_report_command,
    run_sorting_approval_command,
    run_spatial_classify_command,
    run_stac_register_command,
    run_storage_locations_command,
    run_unsorted_intake_command,
)
from map.ingestion.cli_parser import build_parser
from map.ingestion.pipeline import (
    attach_asset,
    load_metadata,
    process_dataset,
    publish_dataset,
    register_dataset,
    register_sorted_media_scan,
    search_datasets,
)
from map.ingestion.s3_scanner import scan_sorted_media
from map.ingestion.sensors import sensor_records_from_csv
from map.ingestion.store import catalog_store_from_settings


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
        return run_metadata_report_command(args)
    if args.command == "unsorted-intake":
        return run_unsorted_intake_command(args)
    if args.command == "spatial-classify":
        return run_spatial_classify_command(args)
    if args.command == "asset-organize":
        return run_asset_organize_command(args)
    if args.command == "derivative-plan":
        return run_derivative_plan_command(args)
    if args.command == "storage-locations":
        return run_storage_locations_command(args)
    if args.command == "stac-register":
        return run_stac_register_command(args, store)
    if args.command == "publish-report":
        return run_publish_report_command(args, store)
    if args.command == "sorting-approval-plan":
        return run_sorting_approval_command(args)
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
        records = sensor_records_from_csv(
            args.source,
            influx_source=args.influx_device_source,
        )
        if not hasattr(store, "save_sensor"):
            raise ValueError("load-sensors requires --store-kind live")
        paths = [store.save_sensor(record) for record in records]
        return {
            "sensor_count": len(records),
            "source": args.source,
            "influx_device_source": args.influx_device_source,
            "paths": paths,
        }
    raise ValueError(f"unknown command: {args.command}")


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
