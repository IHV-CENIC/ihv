"""Define dataset lifecycle and catalog-search CLI commands."""

from __future__ import annotations

import argparse as _argparse
from collections.abc import Callable as _Callable
from typing import Any as _Any

import map.ingestion.pipeline as _pipeline

_Subcommands = _argparse._SubParsersAction
_ParserBuilder = _Callable[[_Subcommands], None]
_CatalogCommandHandler = _Callable[[_argparse.Namespace, _Any], dict[str, _Any]]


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


def _run_register_command(args: _argparse.Namespace, store: _Any) -> dict[str, _Any]:
    """Register one metadata document in the configured catalog."""

    record = _pipeline.register_dataset(_pipeline.load_metadata(args.metadata_json), store)
    return record.to_dict()


def _run_assets_command(args: _argparse.Namespace, store: _Any) -> dict[str, _Any]:
    """Attach one source or derived asset to a catalog dataset."""

    return _pipeline.attach_asset(
        store,
        args.dataset_id,
        asset_uri=args.asset_uri,
        role=args.role,
        asset_id=args.asset_id,
    )


def _run_process_command(args: _argparse.Namespace, store: _Any) -> dict[str, _Any]:
    """Record one processed product against a catalog dataset."""

    return _pipeline.process_dataset(
        store,
        args.dataset_id,
        product_name=args.product_name,
        asset_uri=args.asset_uri,
    )


def _run_publish_command(args: _argparse.Namespace, store: _Any) -> dict[str, _Any]:
    """Publish one catalog dataset and serialize its updated record."""

    return _pipeline.publish_dataset(store, args.dataset_id).to_dict()


def _run_search_command(args: _argparse.Namespace, store: _Any) -> dict[str, _Any]:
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


COMMAND_PARSERS: dict[str, _ParserBuilder] = {
    "assets": _add_assets_parser,
    "process": _add_process_parser,
    "publish": _add_publish_parser,
    "register": _add_register_parser,
    "search": _add_search_parser,
}

CATALOG_COMMANDS: dict[str, _CatalogCommandHandler] = {
    "assets": _run_assets_command,
    "process": _run_process_command,
    "publish": _run_publish_command,
    "register": _run_register_command,
    "search": _run_search_command,
}


__all__ = ["CATALOG_COMMANDS", "COMMAND_PARSERS"]
