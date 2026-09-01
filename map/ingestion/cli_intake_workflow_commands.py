"""Define prepared-intake report workflow CLI commands."""

from __future__ import annotations

import argparse as _argparse
from collections.abc import Callable as _Callable
from typing import Any as _Any

from map.ingestion.asset_organizer import (
    build_asset_organization_report as _build_asset_organization_report,
)
from map.ingestion.cli_output import (
    json_command_result as _json_command_result,
    report_command_result as _report_command_result,
)
from map.ingestion.cli_report_parser import (
    add_report_command_parser as _add_report_command_parser,
)
from map.ingestion.prefixes import DEFAULT_ROOT as _DEFAULT_ROOT
from map.ingestion.sorting_approval_workflow import (
    write_sorting_approval_workflow as _write_sorting_approval_workflow,
)
from map.ingestion.spatial_classifier import (
    build_spatial_classification_report as _build_spatial_classification_report,
)
from map.ingestion.storage_locations import (
    build_storage_location_report as _build_storage_location_report,
)
from map.ingestion.unsorted_intake_options import (
    DEFAULT_SORTED_PREFIX as _DEFAULT_SORTED_PREFIX,
)

_Subcommands = _argparse._SubParsersAction
_ParserBuilder = _Callable[[_Subcommands], None]
_CommandHandler = _Callable[[_argparse.Namespace], dict[str, _Any]]


def _add_spatial_classify_parser(subcommands: _Subcommands) -> None:
    """Register spatial-classification report arguments."""

    parser = _add_report_command_parser(
        subcommands,
        "spatial-classify",
        help="Assign blocks and route IDs in an unsorted intake report from capture geometry.",
    )
    parser.add_argument("--boundary-source", required=True)
    parser.add_argument("--sorted-prefix", default=_DEFAULT_SORTED_PREFIX)
    parser.add_argument("--output")


def _add_asset_organize_parser(subcommands: _Subcommands) -> None:
    """Register canonical asset-organization arguments."""

    parser = _add_report_command_parser(
        subcommands,
        "asset-organize",
        help="Rewrite ready intake candidates to the canonical IHV/SORTED/BLOCKS layout.",
    )
    parser.add_argument("--root", default=_DEFAULT_ROOT)
    parser.add_argument("--output")


def _add_storage_locations_parser(subcommands: _Subcommands) -> None:
    """Register report storage-location arguments."""

    parser = _add_report_command_parser(
        subcommands,
        "storage-locations",
        help="Locate raw, sorted, and processed storage paths in a prepared report.",
    )
    parser.add_argument("--output")


def _add_sorting_approval_parser(subcommands: _Subcommands) -> None:
    """Register sorting approval and rollback-plan arguments."""

    parser = _add_report_command_parser(
        subcommands,
        "sorting-approval-plan",
        help="Create approval and rollback manifests from an unsorted intake report.",
    )
    parser.add_argument("--output", required=True)
    parser.add_argument("--rollback-output", required=True)
    parser.add_argument("--approve-set-id", action="append", default=[])
    parser.add_argument("--approved-by")


def _run_spatial_classify_command(args: _argparse.Namespace) -> dict[str, _Any]:
    """Classify intake records spatially and apply CLI output policy."""

    report = _build_spatial_classification_report(
        args.report,
        boundary_source=args.boundary_source,
        sorted_prefix=args.sorted_prefix,
    )
    return _report_command_result(report, args.output)


def _run_asset_organize_command(args: _argparse.Namespace) -> dict[str, _Any]:
    """Build a canonical asset-organization report and shape its CLI result."""

    report = _build_asset_organization_report(args.report, root=args.root)
    return _report_command_result(report, args.output)


def _run_storage_locations_command(args: _argparse.Namespace) -> dict[str, _Any]:
    """Build a storage-location payload and apply CLI output policy."""

    payload = _build_storage_location_report(args.report)
    return _json_command_result(payload, args.output)


def _run_sorting_approval_command(args: _argparse.Namespace) -> dict[str, _Any]:
    """Write sorting approval and rollback manifests from an intake report."""

    return _write_sorting_approval_workflow(
        args.report,
        args.output,
        args.rollback_output,
        approved_set_ids=args.approve_set_id,
        approved_by=args.approved_by,
    )


COMMAND_PARSERS: dict[str, _ParserBuilder] = {
    "asset-organize": _add_asset_organize_parser,
    "sorting-approval-plan": _add_sorting_approval_parser,
    "spatial-classify": _add_spatial_classify_parser,
    "storage-locations": _add_storage_locations_parser,
}

POST_CATALOG_COMMANDS: dict[str, _CommandHandler] = {
    "asset-organize": _run_asset_organize_command,
    "sorting-approval-plan": _run_sorting_approval_command,
    "spatial-classify": _run_spatial_classify_command,
    "storage-locations": _run_storage_locations_command,
}


__all__ = ["COMMAND_PARSERS", "POST_CATALOG_COMMANDS"]
