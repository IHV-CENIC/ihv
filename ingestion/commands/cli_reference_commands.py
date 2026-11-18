"""Define live spatial-reference map-ingestion CLI commands.

Boundary, sensor, and complete GIS-reference loading require the explicit live catalog store.
This owner keeps those parser specifications beside their thin source-to-persistence adapters.
"""

from __future__ import annotations

import argparse
from typing import Any

from ingestion.commands.cli_command_specs import DirectCommand as _DirectCommand
import ingestion.spatial.boundaries as _boundaries
import ingestion.catalog.catalog_backends as _catalog_backends
import ingestion.spatial.gis_reference_archive as _gis_reference_archive
import ingestion.catalog.sensor_catalog as _sensors

_Subcommands = argparse._SubParsersAction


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


COMMANDS: tuple[_DirectCommand, ...] = (
    _DirectCommand(
        "load-boundaries",
        _add_load_boundaries_parser,
        _run_load_boundaries_command,
        requires_catalog=False,
    ),
    _DirectCommand(
        "load-sensors",
        _add_load_sensors_parser,
        _run_load_sensors_command,
        requires_catalog=False,
    ),
    _DirectCommand(
        "migrate-gis-reference",
        _add_migrate_gis_reference_parser,
        _run_migrate_gis_reference_command,
        requires_catalog=False,
    ),
)


__all__ = ["COMMANDS"]
