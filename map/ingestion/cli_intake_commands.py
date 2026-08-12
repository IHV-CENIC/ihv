"""Define inventory, intake-report, and organization CLI commands.

The command owner keeps intake argument defaults, request adaptation, and result-shaping policy
together. Catalog mutation and derivative execution remain in their separate CLI owners.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from typing import Any

from map.ingestion.asset_organizer import build_asset_organization_report
from map.ingestion.cli_output import json_command_result, report_command_result
from map.ingestion.metadata_report import build_sorted_media_metadata_report
from map.ingestion.metadata_report_options import MetadataReportOptions
from map.ingestion.prefixes import DEFAULT_ROOT
from map.ingestion.s3_scanner import scan_sorted_media
from map.ingestion.sorted_media_scan_contracts import DEFAULT_SORTED_MEDIA_URI
from map.ingestion.sorting_approval_workflow import write_sorting_approval_workflow
from map.ingestion.spatial_classifier import build_spatial_classification_report
from map.ingestion.storage_locations import build_storage_location_report
from map.ingestion.unsorted_intake import build_unsorted_media_intake_report
from map.ingestion.unsorted_intake_options import (
    DEFAULT_SORTED_PREFIX,
    DEFAULT_UNSORTED_MEDIA_URI,
    UnsortedIntakeOptions,
)

_Subcommands = argparse._SubParsersAction
_ParserBuilder = Callable[[_Subcommands], None]
_CommandHandler = Callable[[argparse.Namespace], dict[str, Any]]


def _add_scan_s3_parser(subcommands: _Subcommands) -> None:
    """Register sorted-S3 inventory scan arguments."""

    parser = subcommands.add_parser("scan-s3", help="Scan sorted media objects in S3.")
    parser.add_argument("--s3-uri", default=DEFAULT_SORTED_MEDIA_URI)
    parser.add_argument("--endpoint-url")
    parser.add_argument("--sample-limit", type=int, default=5)
    parser.add_argument("--set-limit", type=int, default=25)


def _add_metadata_report_parser(subcommands: _Subcommands) -> None:
    """Register sorted metadata-report arguments."""

    parser = subcommands.add_parser(
        "metadata-report",
        help="Create a fresh all-file metadata report from sorted S3 media.",
    )
    parser.add_argument("--s3-uri", default=DEFAULT_SORTED_MEDIA_URI)
    parser.add_argument("--endpoint-url")
    parser.add_argument("--output")
    parser.add_argument("--max-sidecar-bytes", type=int, default=64_000)
    parser.add_argument("--no-sidecar-content", action="store_true")
    parser.add_argument("--block-kml-dir")
    parser.add_argument("--parse-embedded-gps", action="store_true")
    parser.add_argument("--max-embedded-gps-files-per-set", type=int, default=0)
    parser.add_argument("--max-embedded-gps-sets", type=int, default=0)
    parser.add_argument("--max-embedded-gps-media-bytes", type=int, default=0)
    parser.add_argument("--embedded-gps-max-points", type=int, default=500)
    parser.add_argument("--embedded-gps-sample-every", type=int, default=1)
    parser.add_argument("--extract-embedded-gps-with-sidecars", action="store_true")
    parser.add_argument("--embedded-gps-cache-root")
    parser.add_argument("--set-report-cache-root")
    parser.add_argument("--record-extractor-outputs", action="store_true")
    parser.add_argument("--extractor-local-root")
    parser.add_argument("--max-extractor-output-bytes", type=int, default=64_000)


def _add_unsorted_intake_parser(subcommands: _Subcommands) -> None:
    """Register unsorted intake-report arguments."""

    parser = subcommands.add_parser(
        "unsorted-intake",
        help="Scan unsorted S3 uploads and write sorting/tagging candidates.",
    )
    parser.add_argument("--s3-uri", default=DEFAULT_UNSORTED_MEDIA_URI)
    parser.add_argument("--endpoint-url")
    parser.add_argument("--sorted-prefix", default=DEFAULT_SORTED_PREFIX)
    parser.add_argument("--sample-limit", type=int, default=25)
    parser.add_argument("--max-sets", type=int)
    parser.add_argument("--max-sidecar-bytes", type=int, default=64_000)
    parser.add_argument("--parse-sidecar-content", action="store_true")
    parser.add_argument("--block-kml-dir")
    parser.add_argument("--parse-embedded-gps", action="store_true")
    parser.add_argument("--max-embedded-gps-files-per-set", type=int, default=0)
    parser.add_argument("--max-embedded-gps-sets", type=int, default=0)
    parser.add_argument("--max-embedded-gps-media-bytes", type=int, default=0)
    parser.add_argument("--embedded-gps-max-points", type=int, default=500)
    parser.add_argument("--processed-copy-report-path")
    parser.add_argument("--record-extractor-outputs", action="store_true")
    parser.add_argument("--extractor-local-root")
    parser.add_argument("--max-extractor-output-bytes", type=int, default=64_000)
    parser.add_argument("--output")


def _add_spatial_classify_parser(subcommands: _Subcommands) -> None:
    """Register spatial-classification report arguments."""

    parser = subcommands.add_parser(
        "spatial-classify",
        help="Assign blocks and route IDs in an unsorted intake report from capture geometry.",
    )
    parser.add_argument("--report", required=True)
    parser.add_argument("--block-kml-dir", required=True)
    parser.add_argument("--sorted-prefix", default=DEFAULT_SORTED_PREFIX)
    parser.add_argument("--output")


def _add_asset_organize_parser(subcommands: _Subcommands) -> None:
    """Register canonical asset-organization arguments."""

    parser = subcommands.add_parser(
        "asset-organize",
        help="Rewrite ready intake candidates to the canonical IHV/SORTED/BLOCKS layout.",
    )
    parser.add_argument("--report", required=True)
    parser.add_argument("--root", default=DEFAULT_ROOT)
    parser.add_argument("--output")


def _add_storage_locations_parser(subcommands: _Subcommands) -> None:
    """Register report storage-location arguments."""

    parser = subcommands.add_parser(
        "storage-locations",
        help="Locate raw, sorted, and processed storage paths in a prepared report.",
    )
    parser.add_argument("--report", required=True)
    parser.add_argument("--output")


def _add_sorting_approval_parser(subcommands: _Subcommands) -> None:
    """Register sorting approval and rollback-plan arguments."""

    parser = subcommands.add_parser(
        "sorting-approval-plan",
        help="Create approval and rollback manifests from an unsorted intake report.",
    )
    parser.add_argument("--report", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--rollback-output", required=True)
    parser.add_argument("--approve-set-id", action="append", default=[])
    parser.add_argument("--approved-by")


def _run_scan_s3_command(args: argparse.Namespace) -> dict[str, Any]:
    """Scan sorted S3 media and apply the requested result limits."""

    return scan_sorted_media(
        args.s3_uri,
        endpoint_url=args.endpoint_url,
        sample_limit=args.sample_limit,
    ).to_dict(set_limit=args.set_limit)


def _run_metadata_report_command(args: argparse.Namespace) -> dict[str, Any]:
    """Build a sorted metadata report and apply CLI output policy."""

    report = build_sorted_media_metadata_report(_metadata_report_options(args))
    return report_command_result(report, args.output)


def _run_unsorted_intake_command(args: argparse.Namespace) -> dict[str, Any]:
    """Build an unsorted intake report and apply CLI output policy."""

    report = build_unsorted_media_intake_report(_unsorted_intake_options(args))
    return report_command_result(report, args.output)


def _run_spatial_classify_command(args: argparse.Namespace) -> dict[str, Any]:
    """Classify intake records spatially and apply CLI output policy."""

    report = build_spatial_classification_report(
        args.report,
        boundary_source=args.block_kml_dir,
        sorted_prefix=args.sorted_prefix,
    )
    return report_command_result(report, args.output)


def _run_asset_organize_command(args: argparse.Namespace) -> dict[str, Any]:
    """Build a canonical asset-organization report and shape its CLI result."""

    report = build_asset_organization_report(args.report, root=args.root)
    return report_command_result(report, args.output)


def _run_storage_locations_command(args: argparse.Namespace) -> dict[str, Any]:
    """Build a storage-location payload and apply CLI output policy."""

    payload = build_storage_location_report(args.report)
    return json_command_result(payload, args.output)


def _run_sorting_approval_command(args: argparse.Namespace) -> dict[str, Any]:
    """Write sorting approval and rollback manifests from an intake report."""

    return write_sorting_approval_workflow(
        args.report,
        args.output,
        args.rollback_output,
        approved_set_ids=args.approve_set_id,
        approved_by=args.approved_by,
    )


def _metadata_report_options(args: argparse.Namespace) -> MetadataReportOptions:
    """Build sorted metadata report options from parsed CLI arguments."""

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
    """Build unsorted intake report options from parsed CLI arguments."""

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


COMMAND_PARSERS: dict[str, _ParserBuilder] = {
    "asset-organize": _add_asset_organize_parser,
    "metadata-report": _add_metadata_report_parser,
    "scan-s3": _add_scan_s3_parser,
    "sorting-approval-plan": _add_sorting_approval_parser,
    "spatial-classify": _add_spatial_classify_parser,
    "storage-locations": _add_storage_locations_parser,
    "unsorted-intake": _add_unsorted_intake_parser,
}

POST_CATALOG_COMMANDS: dict[str, _CommandHandler] = {
    "asset-organize": _run_asset_organize_command,
    "metadata-report": _run_metadata_report_command,
    "scan-s3": _run_scan_s3_command,
    "sorting-approval-plan": _run_sorting_approval_command,
    "spatial-classify": _run_spatial_classify_command,
    "storage-locations": _run_storage_locations_command,
    "unsorted-intake": _run_unsorted_intake_command,
}


__all__ = ["COMMAND_PARSERS", "POST_CATALOG_COMMANDS"]
