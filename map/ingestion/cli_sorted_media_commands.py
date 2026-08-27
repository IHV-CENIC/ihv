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
from map.ingestion.media_inspection_options import (
    MediaInspectionOptions as _MediaInspectionOptions,
    add_media_inspection_arguments as _add_media_inspection_arguments,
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
    parser.add_argument("--boundary-source")
    _add_media_inspection_arguments(parser)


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

    media_inspection = _MediaInspectionOptions.from_cli_namespace(args)
    return _MetadataReportOptions(
        uri=args.s3_uri,
        endpoint_url=args.endpoint_url,
        max_sidecar_bytes=args.max_sidecar_bytes,
        parse_sidecar_content=not args.no_sidecar_content,
        boundary_source=args.boundary_source,
        **media_inspection.as_kwargs(),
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
