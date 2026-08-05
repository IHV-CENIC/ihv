"""Define catalog-oriented map-ingestion CLI commands.

This owner keeps catalog argument specifications beside their thin request adapters. The
process-level parser and dispatcher compose the exported registries without knowing catalog
implementation details.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from typing import Any

import map.ingestion.boundaries as _boundaries
import map.ingestion.catalog_backends as _catalog_backends
import map.ingestion.gis_reference_archive as _gis_reference_archive
import map.ingestion.pipeline as _pipeline
import map.ingestion.sensors as _sensors
import map.ingestion.sorted_media_registration as _sorted_media_registration
from map.ingestion.cli_output import json_command_result
from map.ingestion.publish_service import apply_publish_report_from_path
from map.ingestion.s3_scanner import DEFAULT_SORTED_MEDIA_URI
from map.ingestion.stac_registrar import register_report_stac_items_from_path

_Subcommands = argparse._SubParsersAction
_ParserBuilder = Callable[[_Subcommands], None]
_CommandHandler = Callable[[argparse.Namespace], dict[str, Any]]
_CatalogCommandHandler = Callable[[argparse.Namespace, Any], dict[str, Any]]


def _add_register_parser(subcommands: _Subcommands) -> None:
    """Register the dataset metadata command arguments."""

    parser = subcommands.add_parser("register", help="Register dataset metadata.")
    parser.add_argument("metadata_json", help="Path to a dataset metadata JSON file.")


def _add_assets_parser(subcommands: _Subcommands) -> None:
    """Register the dataset asset command arguments."""

    parser = subcommands.add_parser("assets", help="Attach an asset URI to a dataset.")
    parser.add_argument("dataset_id")
    parser.add_argument("asset_uri")
    parser.add_argument("--role", default="source")
    parser.add_argument("--asset-id")


def _add_process_parser(subcommands: _Subcommands) -> None:
    """Register the processed-product command arguments."""

    parser = subcommands.add_parser("process", help="Record a processed product.")
    parser.add_argument("dataset_id")
    parser.add_argument("product_name")
    parser.add_argument("--asset-uri")


def _add_publish_parser(subcommands: _Subcommands) -> None:
    """Register the dataset publication command arguments."""

    parser = subcommands.add_parser("publish", help="Publish a dataset.")
    parser.add_argument("dataset_id")


def _add_search_parser(subcommands: _Subcommands) -> None:
    """Register catalog search filter arguments."""

    parser = subcommands.add_parser("search", help="Search the local STAC-like catalog.")
    parser.add_argument("--start-time")
    parser.add_argument("--end-time")
    parser.add_argument(
        "--bbox",
        nargs=4,
        type=float,
        metavar=("MINX", "MINY", "MAXX", "MAXY"),
    )
    parser.add_argument("--block-id")
    parser.add_argument("--asset-class")
    parser.add_argument("--modality")
    parser.add_argument("--source")
    parser.add_argument("--scale")
    parser.add_argument("--processing-state")


def _add_ingest_sorted_parser(subcommands: _Subcommands) -> None:
    """Register sorted-S3 catalog ingestion arguments."""

    parser = subcommands.add_parser(
        "ingest-sorted-s3",
        help="Scan, classify, parse, and register sorted S3 media sets.",
    )
    parser.add_argument("--s3-uri", default=DEFAULT_SORTED_MEDIA_URI)
    parser.add_argument("--endpoint-url")
    parser.add_argument("--sample-limit", type=int, default=25)
    parser.add_argument("--max-sets", type=int)


def _add_stac_register_parser(subcommands: _Subcommands) -> None:
    """Register report-to-STAC command arguments."""

    parser = subcommands.add_parser(
        "stac-register",
        help="Register ready report sets into the selected STAC catalog store.",
    )
    parser.add_argument("--report", required=True)
    parser.add_argument("--max-sets", type=int)
    parser.add_argument("--output")


def _add_publish_report_parser(subcommands: _Subcommands) -> None:
    """Register report publication command arguments."""

    parser = subcommands.add_parser(
        "publish-report",
        help="Publish or keep catalog-only datasets from a registration report.",
    )
    parser.add_argument("--report", required=True)
    parser.add_argument("--dataset-id", action="append", default=[])
    parser.add_argument("--catalog-only", action="store_true")
    parser.add_argument("--output")


def _add_load_boundaries_parser(subcommands: _Subcommands) -> None:
    """Register live boundary-loader arguments."""

    parser = subcommands.add_parser(
        "load-boundaries",
        help="Load typed vineyard blocks and UgCS route boundaries into PostGIS.",
    )
    parser.add_argument("--source", required=True)


def _add_migrate_gis_reference_parser(subcommands: _Subcommands) -> None:
    """Register the complete KMZ-to-PostGIS migration arguments."""

    parser = subcommands.add_parser(
        "migrate-gis-reference",
        help="Migrate a complete KMZ snapshot and queryable features into PostGIS.",
    )
    parser.add_argument(
        "--source",
        default=_gis_reference_archive.DEFAULT_GIS_REFERENCE_SOURCE,
    )
    parser.add_argument(
        "--archive-id",
        default=_gis_reference_archive.DEFAULT_GIS_REFERENCE_ID,
    )


def _add_load_sensors_parser(subcommands: _Subcommands) -> None:
    """Register live sensor-loader arguments."""

    parser = subcommands.add_parser(
        "load-sensors",
        help="Load sensor point locations into the live PostGIS catalog.",
    )
    parser.add_argument("--source", default=_sensors.DEFAULT_SENSOR_SOURCE)
    parser.add_argument(
        "--influx-device-source",
        default=_sensors.DEFAULT_INFLUX_DEVICE_SOURCE,
    )


def _run_load_boundaries_command(args: argparse.Namespace) -> dict[str, Any]:
    """Load parsed boundary records through the explicit live spatial store."""

    store = _catalog_backends.live_catalog_store_from_settings(store_kind=args.store_kind)
    records = _boundaries.boundary_records_from_source(args.source)
    paths = [store.save_boundary(record) for record in records]
    removed_ids = store.reconcile_boundary_taxonomy(records)
    boundary_counts: dict[str, int] = {}
    for record in records:
        boundary_type = str(record["boundary_type"])
        boundary_counts[boundary_type] = boundary_counts.get(boundary_type, 0) + 1
    return {
        "boundary_count": len(records),
        "boundary_counts": boundary_counts,
        "source": args.source,
        "paths": paths,
        "removed_misclassified_boundary_ids": removed_ids,
    }


def _run_load_sensors_command(args: argparse.Namespace) -> dict[str, Any]:
    """Load parsed sensor records through the explicit live spatial store."""

    store = _catalog_backends.live_catalog_store_from_settings(store_kind=args.store_kind)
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


def _run_migrate_gis_reference_command(args: argparse.Namespace) -> dict[str, Any]:
    """Persist the complete source archive and all normalized GIS projections."""

    store = _catalog_backends.live_catalog_store_from_settings(store_kind=args.store_kind)
    archive = _gis_reference_archive.build_gis_reference_archive(
        args.source,
        archive_id=args.archive_id,
    )
    path = store.gis_reference.save(archive)
    return {**_gis_reference_archive.archive_summary(archive), "path": path}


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


def _run_stac_register_command(
    args: argparse.Namespace,
    store: Any,
) -> dict[str, Any]:
    """Register ready report items in the configured STAC catalog."""

    return json_command_result(
        register_report_stac_items_from_path(
            args.report,
            store,
            max_sets=args.max_sets,
        ),
        args.output,
    )


def _run_publish_report_command(
    args: argparse.Namespace,
    store: Any,
) -> dict[str, Any]:
    """Apply catalog publication decisions from a registration report."""

    return json_command_result(
        apply_publish_report_from_path(
            args.report,
            store,
            dataset_ids=args.dataset_id,
            catalog_only=args.catalog_only,
        ),
        args.output,
    )


COMMAND_PARSERS: dict[str, _ParserBuilder] = {
    "assets": _add_assets_parser,
    "ingest-sorted-s3": _add_ingest_sorted_parser,
    "load-boundaries": _add_load_boundaries_parser,
    "load-sensors": _add_load_sensors_parser,
    "migrate-gis-reference": _add_migrate_gis_reference_parser,
    "process": _add_process_parser,
    "publish": _add_publish_parser,
    "publish-report": _add_publish_report_parser,
    "register": _add_register_parser,
    "search": _add_search_parser,
    "stac-register": _add_stac_register_parser,
}

LIVE_SOURCE_COMMANDS: dict[str, _CommandHandler] = {
    "load-boundaries": _run_load_boundaries_command,
    "load-sensors": _run_load_sensors_command,
    "migrate-gis-reference": _run_migrate_gis_reference_command,
}

CATALOG_COMMANDS: dict[str, _CatalogCommandHandler] = {
    "assets": _run_assets_command,
    "ingest-sorted-s3": _run_ingest_sorted_s3_command,
    "process": _run_process_command,
    "publish": _run_publish_command,
    "publish-report": _run_publish_report_command,
    "register": _run_register_command,
    "search": _run_search_command,
    "stac-register": _run_stac_register_command,
}


__all__ = ["CATALOG_COMMANDS", "COMMAND_PARSERS", "LIVE_SOURCE_COMMANDS"]
