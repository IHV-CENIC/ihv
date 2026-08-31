"""Select unchanged set reports that can be reused from a previous JSON payload.

The module exposes only reuse decisions and counts; fingerprint, inventory, refresh-policy, and
index implementations remain private dependencies.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

from scripts.ihv_sorter.models import MediaSet
import scripts.ihv_sorter.set_reuse_fingerprints as _reuse_fingerprints
import scripts.ihv_sorter.set_reuse_inventory as _reuse_inventory
import scripts.ihv_sorter.set_reuse_refresh_policy as _reuse_refresh_policy
from scripts.ihv_sorter.set_reuse_index import SetReuseIndex as _SetReuseIndex
from scripts.time_helpers import utc_now_iso_offset as _utc_now_iso_offset


def reusable_set_record(
    media_set: MediaSet,
    *,
    unsorted_root: Path,
    current_inventory: _reuse_inventory.InventoryPathIndex,
    previous: _SetReuseIndex,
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
    set_key = _reuse_inventory.media_set_relative_path(media_set, unsorted_root)
    previous_record = previous.records.get(set_key)
    if previous_record is None:
        return None
    if str(previous_record.get("status") or "").lower() == "failed":
        return None

    current_fingerprint = _reuse_inventory.set_inventory_fingerprint(
        media_set,
        unsorted_root=unsorted_root,
        inventory_index=current_inventory,
    )
    if _reuse_refresh_policy.needs_sidecar_aware_refresh(
        previous_record,
        current_fingerprint=current_fingerprint,
    ):
        return None
    previous_fingerprint = _reuse_inventory.set_inventory_fingerprint(
        media_set,
        unsorted_root=unsorted_root,
        inventory_index=previous.inventory,
    )
    if (
        current_fingerprint is None
        or previous_fingerprint is None
        or not _reuse_fingerprints.set_inventory_fingerprints_match(
            current_fingerprint,
            previous_fingerprint,
        )
    ):
        return None

    reused_record = copy.deepcopy(previous_record)
    reused_record["reused_from_previous_report"] = True
    reused_record["reused_previous_generated_at"] = previous.generated_at
    reused_record["reused_at"] = _utc_now_iso_offset()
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
