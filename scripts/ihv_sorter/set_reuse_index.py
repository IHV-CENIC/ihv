"""Previous-report indexes for unchanged-set reuse decisions.

The index type and builder are public; inventory normalization remains private to this module.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import scripts.ihv_sorter.set_reuse_inventory as _reuse_inventory


@dataclass(frozen=True)
class SetReuseIndex:
    """Previous-report state needed to reuse unchanged set records.

    Attributes:
        generated_at: Timestamp from the previous report, used to annotate reused records.
        inventory: Path lookup index built from the previous report inventory.
        records: Previous set records keyed by slash-trimmed set path.
    """

    generated_at: str | None
    inventory: _reuse_inventory.InventoryPathIndex
    records: dict[str, dict[str, Any]]


def build_set_reuse_index(previous_report: dict[str, Any] | None) -> SetReuseIndex:
    """Build a previous-report reuse index.

    Args:
        previous_report: Parsed sorter JSON payload from a prior run.

    Returns:
        Reuse index with normalized inventory lookup and prior successful record candidates.
    """
    if not isinstance(previous_report, dict):
        return SetReuseIndex(
            generated_at=None,
            inventory=_reuse_inventory.build_inventory_path_index({}),
            records={},
        )

    records: dict[str, dict[str, Any]] = {}
    for raw_record in previous_report.get("sets") or []:
        if not isinstance(raw_record, dict):
            continue
        set_key = str(raw_record.get("set") or "").strip("/")
        if set_key:
            records[set_key] = raw_record

    return SetReuseIndex(
        generated_at=str(previous_report.get("generated_at") or "") or None,
        inventory=_reuse_inventory.build_inventory_path_index(
            previous_report.get("inventory")
        ),
        records=records,
    )


__all__ = [
    "SetReuseIndex",
    "build_set_reuse_index",
]
