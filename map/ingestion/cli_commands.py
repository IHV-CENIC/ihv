"""Dispatch map-ingestion commands to their direct workflow owners.

The process entrypoint in :mod:`map.ingestion.cli` owns argument parsing and JSON rendering.
This module owns command selection, catalog backend initialization, and the thin request
adapters for core catalog, spatial-loader, scanner, and report workflows.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from typing import Any

import map.ingestion.boundaries as _boundaries
import map.ingestion.catalog_backends as _catalog_backends
import map.ingestion.cli_report_commands as _cli_report_commands
import map.ingestion.pipeline as _pipeline
import map.ingestion.s3_scanner as _s3_scanner
import map.ingestion.sensors as _sensors
import map.ingestion.sorted_media_registration as _sorted_media_registration

_CommandHandler = Callable[[argparse.Namespace], dict[str, Any]]
_CatalogCommandHandler = Callable[[argparse.Namespace, Any], dict[str, Any]]


def run_command(args: argparse.Namespace) -> dict[str, Any]:
    """Run one parsed ingestion command through its registered direct owner.

    Commands that historically bypassed generic catalog initialization still do so. Every
    remaining command initializes the configured catalog before dispatch, including report and
    scanner commands that do not consume the resulting store, preserving the established CLI
    startup and validation contract.

    Args:
        args: Parsed command-line arguments from
            :func:`map.ingestion.cli_parser.build_parser`.

    Returns:
        JSON-serializable result payload from the selected command owner.

    Raises:
        ValueError: If ``args.command`` does not name a registered command.
    """

    if handler := _EARLY_COMMANDS.get(args.command):
        return handler(args)
    if handler := _LIVE_SOURCE_COMMANDS.get(args.command):
        return handler(args)

    store = _catalog_backends.catalog_store_from_settings(
        store_kind=args.store_kind,
        store_root=args.store_root,
    )
    if handler := _CATALOG_COMMANDS.get(args.command):
        return handler(args, store)
    if handler := _POST_CATALOG_COMMANDS.get(args.command):
        return handler(args)
    raise ValueError(f"unknown command: {args.command}")


def _run_load_boundaries_command(args: argparse.Namespace) -> dict[str, Any]:
    """Load parsed boundary records through the explicit live spatial store."""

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


def _run_load_sensors_command(args: argparse.Namespace) -> dict[str, Any]:
    """Load parsed sensor records through the explicit live spatial store."""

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


def _run_register_command(args: argparse.Namespace, store: Any) -> dict[str, Any]:
    """Register one metadata document in the configured catalog."""

    record = _pipeline.register_dataset(_pipeline.load_metadata(args.metadata_json), store)
    return record.to_dict()


def _run_assets_command(args: argparse.Namespace, store: Any) -> dict[str, Any]:
    """Attach one source or derived asset to a catalog dataset."""

    return _pipeline.attach_asset(
        store,
        args.dataset_id,
        asset_uri=args.asset_uri,
        role=args.role,
        asset_id=args.asset_id,
    )


def _run_process_command(args: argparse.Namespace, store: Any) -> dict[str, Any]:
    """Record one processed product against a catalog dataset."""

    return _pipeline.process_dataset(
        store,
        args.dataset_id,
        product_name=args.product_name,
        asset_uri=args.asset_uri,
    )


def _run_publish_command(args: argparse.Namespace, store: Any) -> dict[str, Any]:
    """Publish one catalog dataset and serialize its updated record."""

    return _pipeline.publish_dataset(store, args.dataset_id).to_dict()


def _run_search_command(args: argparse.Namespace, store: Any) -> dict[str, Any]:
    """Search the configured catalog using only explicitly supplied filters."""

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


def _run_scan_s3_command(args: argparse.Namespace) -> dict[str, Any]:
    """Scan sorted S3 media and apply the requested result limits."""

    return _s3_scanner.scan_sorted_media(
        args.s3_uri,
        endpoint_url=args.endpoint_url,
        sample_limit=args.sample_limit,
    ).to_dict(set_limit=args.set_limit)


def _run_ingest_sorted_s3_command(
    args: argparse.Namespace,
    store: Any,
) -> dict[str, Any]:
    """Scan and register sorted S3 media sets in the configured catalog."""

    return _sorted_media_registration.register_sorted_media_scan(
        store,
        uri=args.s3_uri,
        endpoint_url=args.endpoint_url,
        max_sets=args.max_sets,
        sample_limit=args.sample_limit,
    )


_EARLY_COMMANDS: dict[str, _CommandHandler] = {
    "i360-stitch-jobs": _cli_report_commands.run_i360_stitch_jobs_command,
    "scaleodm-submit": _cli_report_commands.run_scaleodm_submit_command,
}

_LIVE_SOURCE_COMMANDS: dict[str, _CommandHandler] = {
    "load-boundaries": _run_load_boundaries_command,
    "load-sensors": _run_load_sensors_command,
}

_CATALOG_COMMANDS: dict[str, _CatalogCommandHandler] = {
    "assets": _run_assets_command,
    "ingest-sorted-s3": _run_ingest_sorted_s3_command,
    "process": _run_process_command,
    "publish": _run_publish_command,
    "publish-report": _cli_report_commands.run_publish_report_command,
    "register": _run_register_command,
    "search": _run_search_command,
    "stac-register": _cli_report_commands.run_stac_register_command,
}

_POST_CATALOG_COMMANDS: dict[str, _CommandHandler] = {
    "asset-organize": _cli_report_commands.run_asset_organize_command,
    "derivative-plan": _cli_report_commands.run_derivative_plan_command,
    "metadata-report": _cli_report_commands.run_metadata_report_command,
    "scan-s3": _run_scan_s3_command,
    "sorting-approval-plan": _cli_report_commands.run_sorting_approval_command,
    "spatial-classify": _cli_report_commands.run_spatial_classify_command,
    "storage-locations": _cli_report_commands.run_storage_locations_command,
    "unsorted-intake": _cli_report_commands.run_unsorted_intake_command,
}


__all__ = ["run_command"]
