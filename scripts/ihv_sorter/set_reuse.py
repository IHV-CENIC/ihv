"""Select unchanged set reports that can be reused from a previous JSON payload."""

from __future__ import annotations

import copy
import datetime as dt
from pathlib import Path
from typing import Any

from ihv_sorter.models import MediaSet
from ihv_sorter import set_reuse_fingerprints as reuse_fingerprints
from ihv_sorter import set_reuse_inventory as reuse_inventory
from ihv_sorter import set_reuse_refresh_policy as reuse_refresh_policy
from ihv_sorter.set_reuse_index import SetReuseIndex


def reusable_set_record(
    media_set: MediaSet,
    *,
    unsorted_root: Path,
    current_inventory: reuse_inventory.InventoryPathIndex,
    previous: SetReuseIndex,
) -> dict[str, Any] | None:
    """Return a copied prior set record when current inventory is unchanged.

    Args:
        media_set: Current media set being considered for reuse.
        unsorted_root: Root path used to derive stable set-relative keys.
        current_inventory: Inventory path index from the current scan.
        previous: Previous-report reuse index.

    Returns:
        A deep-copied prior set record annotated with reuse timestamps, or ``None`` when the
        set should be freshly processed.
    """
    set_key = reuse_inventory.media_set_relative_path(media_set, unsorted_root)
    previous_record = previous.records.get(set_key)
    if previous_record is None:
        return None
    if str(previous_record.get("status") or "").lower() == "failed":
        return None

    current_fingerprint = reuse_inventory.set_inventory_fingerprint(
        media_set,
        unsorted_root=unsorted_root,
        inventory_index=current_inventory,
    )
    if reuse_refresh_policy.needs_sidecar_aware_refresh(
        previous_record,
        current_fingerprint=current_fingerprint,
    ):
        return None
    previous_fingerprint = reuse_inventory.set_inventory_fingerprint(
        media_set,
        unsorted_root=unsorted_root,
        inventory_index=previous.inventory,
    )
    if (
        current_fingerprint is None
        or previous_fingerprint is None
        or not reuse_fingerprints.set_inventory_fingerprints_match(
            current_fingerprint,
            previous_fingerprint,
        )
    ):
        return None

    reused_record = copy.deepcopy(previous_record)
    reused_record["reused_from_previous_report"] = True
    reused_record["reused_previous_generated_at"] = previous.generated_at
    reused_record["reused_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    return reused_record


def count_reused_set_reports(set_reports: list[dict[str, Any]]) -> int:
    """Count report records that were reused from a previous JSON payload.

    Args:
        set_reports: Report records produced for the current run.

    Returns:
        Number of records marked as reused from a previous report.
    """
    return sum(1 for report in set_reports if report.get("reused_from_previous_report"))


__all__ = [
    "count_reused_set_reports",
    "reusable_set_record",
]
