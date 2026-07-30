"""Argument parser construction for map ingestion CLI commands."""

from __future__ import annotations

import argparse
import os

from map.ingestion.boundaries import DEFAULT_BOUNDARY_SOURCE, DEFAULT_BOUNDARY_TYPE
from map.ingestion.i360_stitch_job_support import I360_STITCH_SCRATCH_CLAIM
from map.ingestion.prefixes import DEFAULT_ROOT
from map.ingestion.s3_scanner import DEFAULT_SORTED_MEDIA_URI
from map.ingestion.sensors import DEFAULT_SENSOR_SOURCE
from map.ingestion.sensors import DEFAULT_INFLUX_DEVICE_SOURCE
from map.ingestion.unsorted_intake import DEFAULT_SORTED_PREFIX, DEFAULT_UNSORTED_MEDIA_URI


def build_parser() -> argparse.ArgumentParser:
    """Build the map ingestion CLI parser."""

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
    metadata_report.add_argument("--block-kml-dir")
    metadata_report.add_argument("--parse-embedded-gps", action="store_true")
    metadata_report.add_argument("--max-embedded-gps-files-per-set", type=int, default=0)
    metadata_report.add_argument("--max-embedded-gps-sets", type=int, default=0)
    metadata_report.add_argument("--max-embedded-gps-media-bytes", type=int, default=0)
    metadata_report.add_argument("--embedded-gps-max-points", type=int, default=500)
    metadata_report.add_argument("--embedded-gps-sample-every", type=int, default=1)
    metadata_report.add_argument("--extract-embedded-gps-with-sidecars", action="store_true")
    metadata_report.add_argument("--embedded-gps-cache-root")
    metadata_report.add_argument("--set-report-cache-root")
    metadata_report.add_argument("--record-extractor-outputs", action="store_true")
    metadata_report.add_argument("--extractor-local-root")
    metadata_report.add_argument("--max-extractor-output-bytes", type=int, default=64_000)

    unsorted_intake = subcommands.add_parser(
        "unsorted-intake",
        help="Scan unsorted S3 uploads and write sorting/tagging candidates.",
    )
    unsorted_intake.add_argument("--s3-uri", default=DEFAULT_UNSORTED_MEDIA_URI)
    unsorted_intake.add_argument("--endpoint-url")
    unsorted_intake.add_argument("--sorted-prefix", default=DEFAULT_SORTED_PREFIX)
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
    unsorted_intake.add_argument("--processed-copy-report-path")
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
        help="Rewrite ready intake candidates to the canonical IHV/SORTED/BLOCKS layout.",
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

    scaleodm_submit = subcommands.add_parser(
        "scaleodm-submit",
        help="Plan or submit planned OpenDroneMap jobs to the internal ScaleODM service.",
    )
    scaleodm_submit.add_argument("--report", required=True)
    scaleodm_submit.add_argument("--output", required=True)
    scaleodm_submit.add_argument(
        "--scaleodm-url",
        default=os.environ.get("MAP_SCALEODM_URL"),
        help="ScaleODM base URL; required with --apply (or set MAP_SCALEODM_URL).",
    )
    scaleodm_submit.add_argument(
        "--apply",
        action="store_true",
        help=(
            "Submit tasks; without this flag only a no-side-effect execution plan is written."
        ),
    )

    i360_stitch_jobs = subcommands.add_parser(
        "i360-stitch-jobs",
        help="Render Kubernetes Jobs for planned I360 Media SDK stitching derivatives.",
    )
    i360_stitch_jobs.add_argument("--report", required=True)
    i360_stitch_jobs.add_argument("--output", required=True)
    i360_stitch_jobs.add_argument("--batch-id", required=True)
    i360_stitch_jobs.add_argument(
        "--process-image",
        default=os.environ.get("MAP_I360_STITCH_IMAGE"),
        help=(
            "Image containing the ihv-i360-media-sdk-stitch adapter; required unless "
            "MAP_I360_STITCH_IMAGE is set."
        ),
    )
    i360_stitch_jobs.add_argument(
        "--apply",
        action="store_true",
        help=(
            "Create and wait for source-download, MediaSDK-stitch, and publish Jobs in order. "
            "Without this flag only the manifest is written."
        ),
    )
    i360_stitch_jobs.add_argument(
        "--kubectl",
        default=os.environ.get("KUBECTL", "kubectl"),
        help="kubectl executable used with --apply.",
    )
    i360_stitch_jobs.add_argument(
        "--wait-timeout",
        default="25h",
        help="per-stage kubectl wait timeout used with --apply.",
    )
    i360_stitch_jobs.add_argument(
        "--transfer-node",
        default=os.environ.get("MAP_I360_TRANSFER_NODE"),
        help="Optional Kubernetes hostname pin for the source-download and publish Jobs.",
    )
    i360_stitch_jobs.add_argument(
        "--scratch-claim",
        default=os.environ.get("MAP_I360_STITCH_SCRATCH_CLAIM", I360_STITCH_SCRATCH_CLAIM),
        help="PVC shared by all three stages; defaults to map-direct-odm-scratch.",
    )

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
    load_sensors.add_argument("--influx-device-source", default=DEFAULT_INFLUX_DEVICE_SOURCE)

    return parser


__all__ = ["build_parser"]
