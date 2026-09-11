"""Define unsorted-media intake-report CLI commands."""

from __future__ import annotations

import argparse as _argparse
from collections.abc import Callable as _Callable
from typing import Any as _Any

from ingestion.cli_output import report_command_result as _report_command_result
from ingestion.media_inspection_options import (
    MediaInspectionOptions as _MediaInspectionOptions,
    add_media_inspection_arguments as _add_media_inspection_arguments,
)
from ingestion.unsorted_intake import (
    build_unsorted_media_intake_report as _build_unsorted_media_intake_report,
)
from ingestion.unsorted_intake_options import (
    DEFAULT_SORTED_PREFIX as _DEFAULT_SORTED_PREFIX,
    DEFAULT_UNSORTED_MEDIA_URI as _DEFAULT_UNSORTED_MEDIA_URI,
    UnsortedIntakeOptions as _UnsortedIntakeOptions,
)

_Subcommands = _argparse._SubParsersAction
_ParserBuilder = _Callable[[_Subcommands], None]
_CommandHandler = _Callable[[_argparse.Namespace], dict[str, _Any]]


def _add_unsorted_intake_parser(subcommands: _Subcommands) -> None:
    """Register unsorted intake-report arguments."""

    parser = subcommands.add_parser(
        "unsorted-intake",
        help="Scan unsorted S3 uploads and write sorting/tagging candidates.",
    )
    parser.add_argument("--s3-uri", default=_DEFAULT_UNSORTED_MEDIA_URI)
    parser.add_argument("--endpoint-url")
    parser.add_argument("--sorted-prefix", default=_DEFAULT_SORTED_PREFIX)
    parser.add_argument("--sample-limit", type=int, default=25)
    parser.add_argument("--max-sets", type=int)
    parser.add_argument("--max-sidecar-bytes", type=int, default=64_000)
    parser.add_argument("--parse-sidecar-content", action="store_true")
    parser.add_argument("--boundary-source")
    _add_media_inspection_arguments(parser)
    parser.add_argument("--processed-copy-report-path")
    parser.add_argument("--i360-reference-report-path")
    parser.add_argument("--output")


def _run_unsorted_intake_command(args: _argparse.Namespace) -> dict[str, _Any]:
    """Build an unsorted intake report and apply CLI output policy."""

    report = _build_unsorted_media_intake_report(_unsorted_intake_options(args))
    return _report_command_result(report, args.output)


def _unsorted_intake_options(args: _argparse.Namespace) -> _UnsortedIntakeOptions:
    """Build unsorted intake report options from parsed CLI arguments."""

    media_inspection = _MediaInspectionOptions.from_cli_namespace(args)
    return _UnsortedIntakeOptions(
        uri=args.s3_uri,
        endpoint_url=args.endpoint_url,
        sorted_prefix=args.sorted_prefix,
        sample_limit=args.sample_limit,
        max_sets=args.max_sets,
        max_sidecar_bytes=args.max_sidecar_bytes,
        parse_sidecar_content=args.parse_sidecar_content,
        boundary_source=args.boundary_source,
        processed_copy_report_path=args.processed_copy_report_path,
        i360_reference_report_path=args.i360_reference_report_path,
        **media_inspection.as_kwargs(),
    )


COMMAND_PARSERS: dict[str, _ParserBuilder] = {
    "unsorted-intake": _add_unsorted_intake_parser,
}

POST_CATALOG_COMMANDS: dict[str, _CommandHandler] = {
    "unsorted-intake": _run_unsorted_intake_command,
}


__all__ = ["COMMAND_PARSERS", "POST_CATALOG_COMMANDS"]
