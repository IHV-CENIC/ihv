"""Define derivative planning and I360 execution CLI commands."""

from __future__ import annotations

import argparse
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

from map.ingestion.cli_output import report_command_result
from map.ingestion.cli_report_parser import add_report_command_parser
from map.ingestion.derivative_generator import build_derivative_generation_report
from map.ingestion.i360_stitch_job_support import I360_STITCH_SCRATCH_CLAIM
from map.ingestion.i360_stitch_manifest import write_i360_stitch_kubernetes_list
from map.ingestion.i360_stitch_runner import run_i360_stitch_jobs
from scripts.json_helpers import load_json_object

_Subcommands = argparse._SubParsersAction
_ParserBuilder = Callable[[_Subcommands], None]
_CommandHandler = Callable[[argparse.Namespace], dict[str, Any]]


def _add_derivative_plan_parser(subcommands: _Subcommands) -> None:
    """Register derivative-plan report arguments."""

    parser = add_report_command_parser(
        subcommands,
        "derivative-plan",
        help="Plan derivative products for ready organized intake candidates.",
    )
    parser.add_argument("--output")


def _add_i360_stitch_jobs_parser(subcommands: _Subcommands) -> None:
    """Register I360 stitch manifest and execution arguments."""

    parser = add_report_command_parser(
        subcommands,
        "i360-stitch-jobs",
        help="Render Kubernetes Jobs for planned I360 Media SDK stitching derivatives.",
    )
    parser.add_argument("--output", required=True)
    parser.add_argument("--batch-id", required=True)
    parser.add_argument(
        "--process-image",
        default=os.environ.get("MAP_I360_STITCH_IMAGE"),
        help=(
            "Image containing the ihv-i360-media-sdk-stitch adapter; required unless "
            "MAP_I360_STITCH_IMAGE is set."
        ),
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help=(
            "Create and wait for source-download, MediaSDK-stitch, and publish Jobs in order. "
            "Without this flag only the manifest is written."
        ),
    )
    parser.add_argument(
        "--kubectl",
        default=os.environ.get("KUBECTL", "kubectl"),
        help="kubectl executable used with --apply.",
    )
    parser.add_argument(
        "--wait-timeout",
        default="25h",
        help="per-stage kubectl wait timeout used with --apply.",
    )
    parser.add_argument(
        "--transfer-node",
        default=os.environ.get("MAP_I360_TRANSFER_NODE"),
        help="Optional Kubernetes hostname pin for the source-download and publish Jobs.",
    )
    parser.add_argument(
        "--scratch-claim",
        default=os.environ.get("MAP_I360_STITCH_SCRATCH_CLAIM", I360_STITCH_SCRATCH_CLAIM),
        help="PVC shared by all three stages; defaults to map-direct-odm-scratch.",
    )


def _run_derivative_plan_command(args: argparse.Namespace) -> dict[str, Any]:
    """Build a derivative plan and apply CLI report-output policy."""

    report = build_derivative_generation_report(args.report)
    return report_command_result(report, args.output)


def _run_i360_stitch_jobs_command(args: argparse.Namespace) -> dict[str, Any]:
    """Write and optionally execute the ordered I360 Kubernetes Jobs."""

    if not args.process_image:
        raise ValueError("--process-image or MAP_I360_STITCH_IMAGE is required")
    result = write_i360_stitch_kubernetes_list(
        args.report,
        args.output,
        batch_id=args.batch_id,
        process_image=args.process_image,
        transfer_node=args.transfer_node,
        scratch_claim=args.scratch_claim,
    )
    if args.apply:
        manifest = load_json_object(Path(args.output))
        result["execution"] = run_i360_stitch_jobs(
            manifest,
            kubectl_binary=args.kubectl,
            wait_timeout=args.wait_timeout,
        )
    return result


COMMAND_PARSERS: dict[str, _ParserBuilder] = {
    "derivative-plan": _add_derivative_plan_parser,
    "i360-stitch-jobs": _add_i360_stitch_jobs_parser,
}

EARLY_COMMANDS: dict[str, _CommandHandler] = {
    "i360-stitch-jobs": _run_i360_stitch_jobs_command,
}

POST_CATALOG_COMMANDS: dict[str, _CommandHandler] = {
    "derivative-plan": _run_derivative_plan_command,
}


__all__ = ["COMMAND_PARSERS", "EARLY_COMMANDS", "POST_CATALOG_COMMANDS"]
