"""Define report-driven catalog ingestion, registration, and publication CLI commands."""

from __future__ import annotations

import argparse as _argparse
from collections.abc import Callable as _Callable
from typing import Any as _Any

import map.ingestion.sorted_media_registration as _sorted_media_registration
from map.ingestion.cli_output import json_command_result as _json_command_result
from map.ingestion.cli_report_parser import (
    add_report_command_parser as _add_report_command_parser,
)
from map.ingestion.publish_service import (
    apply_publish_report_from_path as _apply_publish_report_from_path,
)
from map.ingestion.sorted_media_scan_contracts import (
    DEFAULT_SORTED_MEDIA_URI as _DEFAULT_SORTED_MEDIA_URI,
)
from map.ingestion.stac_registrar import (
    register_report_stac_items_from_path as _register_report_stac_items_from_path,
)

_Subcommands = _argparse._SubParsersAction
_ParserBuilder = _Callable[[_Subcommands], None]
_CatalogCommandHandler = _Callable[[_argparse.Namespace, _Any], dict[str, _Any]]


def _add_ingest_sorted_parser(subcommands: _Subcommands) -> None:
    """Register sorted-S3 catalog ingestion arguments."""

    parser = subcommands.add_parser(
        "ingest-sorted-s3",
        help="Scan, classify, parse, and register sorted S3 media sets.",
    )
    parser.add_argument("--s3-uri", default=_DEFAULT_SORTED_MEDIA_URI)
    parser.add_argument("--endpoint-url")
    parser.add_argument("--sample-limit", type=int, default=25)
    parser.add_argument("--max-sets", type=int)


def _add_stac_register_parser(subcommands: _Subcommands) -> None:
    """Register report-to-STAC command arguments."""

    parser = _add_report_command_parser(
        subcommands,
        "stac-register",
        help="Register ready report sets into the selected STAC catalog store.",
    )
    parser.add_argument("--max-sets", type=int)
    parser.add_argument("--output")


def _add_publish_report_parser(subcommands: _Subcommands) -> None:
    """Register report publication command arguments."""

    parser = _add_report_command_parser(
        subcommands,
        "publish-report",
        help="Publish or keep catalog-only datasets from a registration report.",
    )
    parser.add_argument("--dataset-id", action="append", default=[])
    parser.add_argument("--catalog-only", action="store_true")
    parser.add_argument("--output")


def _run_ingest_sorted_s3_command(
    args: _argparse.Namespace,
    store: _Any,
) -> dict[str, _Any]:
    """Scan and register sorted S3 media sets in the configured catalog."""

    return _sorted_media_registration.register_sorted_media_scan(
        store,
        uri=args.s3_uri,
        endpoint_url=args.endpoint_url,
        max_sets=args.max_sets,
        sample_limit=args.sample_limit,
    )


def _run_stac_register_command(
    args: _argparse.Namespace,
    store: _Any,
) -> dict[str, _Any]:
    """Register ready report items in the configured STAC catalog."""

    return _json_command_result(
        _register_report_stac_items_from_path(
            args.report,
            store,
            max_sets=args.max_sets,
        ),
        args.output,
    )


def _run_publish_report_command(
    args: _argparse.Namespace,
    store: _Any,
) -> dict[str, _Any]:
    """Apply catalog publication decisions from a registration report."""

    return _json_command_result(
        _apply_publish_report_from_path(
            args.report,
            store,
            dataset_ids=args.dataset_id,
            catalog_only=args.catalog_only,
        ),
        args.output,
    )


COMMAND_PARSERS: dict[str, _ParserBuilder] = {
    "ingest-sorted-s3": _add_ingest_sorted_parser,
    "publish-report": _add_publish_report_parser,
    "stac-register": _add_stac_register_parser,
}

CATALOG_COMMANDS: dict[str, _CatalogCommandHandler] = {
    "ingest-sorted-s3": _run_ingest_sorted_s3_command,
    "publish-report": _run_publish_report_command,
    "stac-register": _run_stac_register_command,
}


__all__ = ["CATALOG_COMMANDS", "COMMAND_PARSERS"]
