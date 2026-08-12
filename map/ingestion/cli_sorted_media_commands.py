"""Define sorted-media inventory and metadata-report CLI commands."""

from __future__ import annotations

import argparse as _argparse
from collections.abc import Callable as _Callable
from typing import Any as _Any

from map.ingestion.cli_output import report_command_result as _report_command_result
from map.ingestion.metadata_report import (
    build_sorted_media_metadata_report as _build_sorted_media_metadata_report,
)
from map.ingestion.metadata_report_options import (
    MetadataReportOptions as _MetadataReportOptions,
)
from map.ingestion.s3_scanner import scan_sorted_media as _scan_sorted_media
from map.ingestion.sorted_media_scan_contracts import (
    DEFAULT_SORTED_MEDIA_URI as _DEFAULT_SORTED_MEDIA_URI,
)

_Subcommands = _argparse._SubParsersAction
_ParserBuilder = _Callable[[_Subcommands], None]
_CommandHandler = _Callable[[_argparse.Namespace], dict[str, _Any]]


def _add_scan_s3_parser(subcommands: _Subcommands) -> None:
    """Register sorted-S3 inventory scan arguments."""

    parser = subcommands.add_parser("scan-s3", help="Scan sorted media objects in S3.")
    parser.add_argument("--s3-uri", default=_DEFAULT_SORTED_MEDIA_URI)
    parser.add_argument("--endpoint-url")
    parser.add_argument("--sample-limit", type=int, default=5)
    parser.add_argument("--set-limit", type=int, default=25)


def _add_metadata_report_parser(subcommands: _Subcommands) -> None:
    """Register sorted metadata-report arguments."""

    parser = subcommands.add_parser(
        "metadata-report",
        help="Create a fresh all-file metadata report from sorted S3 media.",
    )
    parser.add_argument("--s3-uri", default=_DEFAULT_SORTED_MEDIA_URI)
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


def _run_scan_s3_command(args: _argparse.Namespace) -> dict[str, _Any]:
    """Scan sorted S3 media and apply the requested result limits."""

    return _scan_sorted_media(
        args.s3_uri,
        endpoint_url=args.endpoint_url,
        sample_limit=args.sample_limit,
    ).to_dict(set_limit=args.set_limit)


def _run_metadata_report_command(args: _argparse.Namespace) -> dict[str, _Any]:
    """Build a sorted metadata report and apply CLI output policy."""

    report = _build_sorted_media_metadata_report(_metadata_report_options(args))
    return _report_command_result(report, args.output)


def _metadata_report_options(args: _argparse.Namespace) -> _MetadataReportOptions:
    """Build sorted metadata report options from parsed CLI arguments."""

    return _MetadataReportOptions(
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


COMMAND_PARSERS: dict[str, _ParserBuilder] = {
    "metadata-report": _add_metadata_report_parser,
    "scan-s3": _add_scan_s3_parser,
}

POST_CATALOG_COMMANDS: dict[str, _CommandHandler] = {
    "metadata-report": _run_metadata_report_command,
    "scan-s3": _run_scan_s3_command,
}


__all__ = ["COMMAND_PARSERS", "POST_CATALOG_COMMANDS"]
