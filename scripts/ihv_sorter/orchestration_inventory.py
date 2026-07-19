"""Inventory preparation helpers for sorter orchestration runs."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from scripts.ihv_sorter.models import S3Context
from scripts.ihv_sorter.runtime import iso_utc_from_mtime
from scripts.ihv_sorter.s3_media_localization import s3_key_from_rel
from scripts.ihv_sorter.scan_inventory import (
    build_local_inventory,
    build_s3_inventory,
)
from scripts.ihv_sorter.scan_inventory_reports import (
    build_inventory_tree,
    diff_inventory,
)
from scripts.ihv_sorter.set_date_metadata_resolution import load_media_metadata_cache


def prepare_sorter_inventory(
    unsorted_root: Path,
    *,
    previous_report: dict[str, Any] | None,
    s3ctx: S3Context | None,
) -> tuple[
    dict[str, dict[str, Any]],
    dict[str, dict[str, Any]],
    dict[str, Any],
    dict[str, list[dict[str, Any]]],
]:
    """Build inventory-derived payloads required by one sorter run.

    Args:
        unsorted_root: Local root used for filesystem inventory scans.
        previous_report: Optional previous JSON report used for metadata reuse and diffing.
        s3ctx: Optional S3 context. When present, inventory comes from S3 object
            metadata.

    Returns:
        The inventory, media metadata cache, inventory tree, and diff changes.
    """
    if s3ctx is not None:
        inventory = build_s3_inventory(s3ctx)
    else:
        inventory = build_local_inventory(
            unsorted_root,
            iso_utc_from_mtime=iso_utc_from_mtime,
        )

    media_metadata = load_media_metadata_cache(
        previous_report,
        inventory,
        s3ctx,
        s3_key_from_rel=s3_key_from_rel,
    )
    tree = build_inventory_tree(inventory)
    changes = diff_inventory(
        previous_report.get("inventory") if previous_report else None,
        inventory,
    )
    return inventory, media_metadata, tree, changes


__all__ = ["prepare_sorter_inventory"]
