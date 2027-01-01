#!/usr/bin/env python3
"""Add a rerun of a published direct-ODM set, or promote a reviewed rerun, by hand.

The Dagster jobs ``map_direct_odm_rerun_job`` and ``map_direct_odm_promote_job`` are the way
to do both. This command is a fallback for a recovery. Run it where the manifest claim and the
catalog settings are, such as a copy of the Dagster run Pod. ``add`` reads the set in the
folder that holds it now, from the catalog and the sorted-media metadata report that the batch
tick reads. It refuses while a Dagster run that writes the manifest is queued or active.
``promote`` leaves the manifest as it is.

Example:
    python -m ingestion.odm.direct.rerun_batch add \
      --manifest /var/lib/map-ingestion/reports/direct-odm-batch-approval.json \
      --report-root /var/lib/map-ingestion/reports \
      --metadata-report /var/lib/map-ingestion/reports/sorted-media-metadata-report.json \
      --dataset-id drone-multispectral-20260529-dji-202605291431-007 \
      --run-token recipe-1223 --approved-by "Joseph Ording" \
      --reason "rerun with the current recipe"

    python -m ingestion.odm.direct.rerun_batch promote \
      --manifest /var/lib/map-ingestion/reports/direct-odm-batch-approval.json \
      --report-root /var/lib/map-ingestion/reports \
      --dataset-id drone-multispectral-20260529-dji-202605291431-007-recipe-1223 \
      --reason "the rerun review is clean" --dry-run
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from common.io.json_helpers import load_json_object
from ingestion.catalog.catalog_backends import catalog_store_from_settings
from ingestion.odm.direct.batch_process_job import DEFAULT_ODM_MESH_SIZE
from ingestion.odm.direct.batch_reruns import (
    DAGSTER_GRAPHQL_URL,
    RerunCatalog,
    add_rerun_entry,
    dagster_active_manifest_runs,
)
from ingestion.odm.direct.pose_recipe import POSE_RECIPE_MODES
from ingestion.odm.direct.rerun_promotion import promote_manifest_entry

ACTIVE_RUN_EXIT = 3


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse one ``add`` or ``promote`` request.

    Args:
        argv: Optional command-line arguments. Defaults to process arguments.

    Returns:
        Parsed command and its options.
    """

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add", help="Add a rerun entry of a published set.")
    promote = commands.add_parser("promote", help="List a reviewed rerun and retire the old.")
    for command in (add, promote):
        command.add_argument("--manifest", required=True, help="Direct-ODM approval manifest.")
        command.add_argument("--report-root", required=True, help="Root for operator audits.")
        command.add_argument("--reason", required=True, help="Why we take this action.")
        command.add_argument(
            "--store-kind", default="live", help="Catalog backend: live or local."
        )
        command.add_argument("--store-root", default="", help="Root of a local catalog.")
    source = add.add_mutually_exclusive_group(required=True)
    source.add_argument("--dataset-id", help="Source dataset ID of the set.")
    source.add_argument("--map-id", help="Map of several sets whose group to rerun.")
    add.add_argument("--run-token", required=True, help="Token of the rerun folder and ID.")
    add.add_argument("--approved-by", required=True, help="Who approves the rerun.")
    add.add_argument("--pose-recipe", choices=POSE_RECIPE_MODES, help="Pose recipe mode.")
    add.add_argument("--keep-workspace", action="store_true", help="Keep the ODM workspace.")
    add.add_argument(
        "--odm-stage-memory-gib",
        type=_stage_memory,
        action="append",
        metavar="STAGE=GIB",
        help="Memory of one ODM stage, such as dense=96. Give it once for each stage.",
    )
    add.add_argument(
        "--allow-oblique",
        action="store_true",
        help="Admit photos more than 10 degrees off nadir. The review still lists them.",
    )
    add.add_argument(
        "--heading-offset",
        type=float,
        help="Heading offset in degrees. It replaces the measured offset of the pose recipe.",
    )
    add.add_argument(
        "--auto-promote",
        action="store_true",
        help="Let the batch tick promote the rerun after a clean quality review.",
    )
    add.add_argument(
        "--accept-heading-scatter",
        action="store_true",
        help="Pass the scatter tests of the pose recipe. We review the map before promotion.",
    )
    add.add_argument(
        "--metadata-report",
        required=True,
        help="Sorted-media metadata report that the batch tick reads.",
    )
    add.add_argument(
        "--workspace-mode",
        choices=("node_local", "cephfs_staged"),
        help="Run ODM node-local, or as stage Jobs on the West claim.",
    )
    add.add_argument(
        "--odm-mesh-size",
        type=int,
        help=(
            f"Vertices of the ODM 2.5D mesh. Our default is {DEFAULT_ODM_MESH_SIZE},"
            " and the ODM default is 200000."
        ),
    )
    add.add_argument(
        "--reuse-workspace-of",
        metavar="DATASET_ID",
        help="Completed run of the same set: start at products from its uploaded workspace.",
    )
    add.add_argument(
        "--dagster-url", default=DAGSTER_GRAPHQL_URL, help="Dagster GraphQL endpoint."
    )
    promote.add_argument("--dataset-id", required=True, help="ID of the rerun entry.")
    promote.add_argument(
        "--accept-flagged", action="store_true", help="Promote after a flagged review."
    )
    promote.add_argument("--dry-run", action="store_true", help="Print the changes only.")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run one command and print its result as JSON.

    Args:
        argv: Optional command-line arguments. Defaults to process arguments.

    Returns:
        Zero on success. ``3`` when a manifest run became active during an ``add`` write, so
        we check the entry again after that run ends.
    """

    args = parse_args(argv)
    if args.store_kind != "live" and not args.store_root:
        raise ValueError("a local catalog needs --store-root")
    store = catalog_store_from_settings(store_kind=args.store_kind, store_root=args.store_root)
    try:
        if args.command == "promote":
            promotion = promote_manifest_entry(
                approval_manifest_path=args.manifest,
                report_root=args.report_root,
                dataset_id=args.dataset_id,
                reason=args.reason,
                store=store,
                record_by=None,
                accept_flagged=args.accept_flagged,
                dry_run=args.dry_run,
            )
            print(json.dumps(promotion, sort_keys=True))
            return 0
        catalog = RerunCatalog.from_store(store)
    finally:
        close = getattr(store, "close", None)
        if callable(close):
            close()
    result = add_rerun_entry(
        approval_manifest_path=args.manifest,
        report_root=args.report_root,
        dataset_id=args.dataset_id or "",
        map_id=args.map_id or "",
        run_token=args.run_token,
        reason=args.reason,
        approved_by=args.approved_by,
        active_runs=lambda: dagster_active_manifest_runs(args.dagster_url),
        metadata_report=load_json_object(Path(args.metadata_report)),
        catalog=catalog,
        overrides=_overrides(args),
    )
    print(json.dumps(result, sort_keys=True))
    return ACTIVE_RUN_EXIT if result.get("active_runs_after_write") else 0


def _stage_memory(text: str) -> tuple[str, int]:
    """Return the stage and the GiB of one ``STAGE=GIB`` argument."""

    stage, separator, gib = text.partition("=")
    if not separator or not gib.isdigit():
        raise argparse.ArgumentTypeError(f"expected STAGE=GIB, such as dense=96: {text!r}")
    return stage, int(gib)


def _overrides(args: argparse.Namespace) -> dict[str, Any]:
    """Return the entry overrides that the command line sets."""

    overrides: dict[str, Any] = {}
    if args.pose_recipe is not None:
        overrides["pose_recipe"] = args.pose_recipe
    if args.keep_workspace:
        overrides["keep_workspace"] = True
    if args.odm_stage_memory_gib is not None:
        overrides["odm_stage_memory_gib"] = dict(args.odm_stage_memory_gib)
    if args.allow_oblique:
        overrides["allow_oblique"] = True
    if args.heading_offset is not None:
        overrides["heading_offset"] = args.heading_offset
    if args.auto_promote:
        overrides["auto_promote"] = True
    if args.accept_heading_scatter:
        overrides["accept_heading_scatter"] = True
    if args.workspace_mode is not None:
        overrides["workspace_mode"] = args.workspace_mode
    if args.odm_mesh_size is not None:
        overrides["odm_mesh_size"] = args.odm_mesh_size
    if args.reuse_workspace_of is not None:
        overrides["reuse_workspace_of"] = args.reuse_workspace_of
    return overrides


if __name__ == "__main__":
    raise SystemExit(main())
