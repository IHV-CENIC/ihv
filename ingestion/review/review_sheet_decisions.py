"""Parse editable review-sheet CSV rows into typed operator actions.

The review-table job generates the CSV schema consumed here. Review-action
input merging uses :class:`ReviewSheetActions` directly so CSV-specific action
policy does not leak into generic form-input parsing or workflow orchestration.
"""

from __future__ import annotations

import csv
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ingestion.review.review_decisions import parse_set_id_list, split_review_set_id


@dataclass
class ReviewSheetActions:
    """Normalized operator actions collected from one editable review sheet.

    Attributes:
        approve_set_ids: Original or generated split set IDs approved by rows.
        reject_set_ids: Set IDs explicitly rejected by rows.
        ignored_set_ids: Set IDs excluded from review-action processing.
        ignored_relative_set_paths: Exact intake paths excluded by ignore rows.
        block_overrides: Reviewed single-block assignments keyed by set ID.
        split_block_overrides: Reviewed split-block lists keyed by original set
            ID.
        review_notes: Non-empty operator notes keyed by set ID.
        reviewed_by: First non-empty reviewer identity in sheet order.
    """

    approve_set_ids: list[str] = field(default_factory=list)
    reject_set_ids: list[str] = field(default_factory=list)
    ignored_set_ids: list[str] = field(default_factory=list)
    ignored_relative_set_paths: list[str] = field(default_factory=list)
    block_overrides: dict[str, str] = field(default_factory=dict)
    split_block_overrides: dict[str, list[str]] = field(default_factory=dict)
    review_notes: dict[str, str] = field(default_factory=dict)
    reviewed_by: str = ""


@dataclass(frozen=True)
class _ReviewSheetRow:
    """Parsed decision fields from one non-empty review-sheet row.

    Attributes:
        set_id: Stable identifier for the reviewed source set.
        action: Unmodified operator action token.
        block_id: Operator-selected block or comma-separated split blocks.
        relative_set_path: Exact intake path used by ``ignore`` decisions.
        note: Optional operator explanation.
        reviewer: Optional operator identity.
    """

    set_id: str
    action: str
    block_id: str
    relative_set_path: str
    note: str
    reviewer: str


def parse_review_sheet(path: str | Path | None) -> ReviewSheetActions:
    """Parse editable review CSV decisions generated from the review table.

    Missing paths produce an empty typed result so Dagster defaults can run
    before an editable sheet exists. The parser accepts only ``approve``,
    ``ignore``, ``reject``, ``set_block``, and ``split`` actions. Split rows
    generate one approved candidate ID per reviewed destination.

    Args:
        path: Decision-sheet CSV path, or ``None`` when no sheet should be
            imported.

    Returns:
        Typed approve, reject, ignore, block, split, note, and reviewer actions
        in sheet order.

    Raises:
        OSError: If an existing sheet cannot be opened or read.
        csv.Error: If the CSV reader encounters malformed CSV input.

    Examples:
        >>> parse_review_sheet(None).approve_set_ids
        []
    """

    if not path:
        return ReviewSheetActions()
    review_path = Path(path)
    if not review_path.exists():
        return ReviewSheetActions()

    actions = ReviewSheetActions()
    with review_path.open(encoding="utf-8", newline="") as handle:
        for raw_row in csv.DictReader(handle):
            row = _normalized_review_sheet_row(raw_row)
            if row is not None:
                _apply_review_sheet_row(actions, row)
    return actions


def _normalized_review_sheet_row(
    row: Mapping[str, Any],
) -> _ReviewSheetRow | None:
    """Return parsed fields for a row with a non-empty set ID.

    Args:
        row: CSV field mapping from :class:`csv.DictReader`.

    Returns:
        Parsed row values, or ``None`` when the row has no set ID.
    """

    set_id = str(row.get("set_id") or "").strip()
    if not set_id:
        return None
    return _ReviewSheetRow(
        set_id=set_id,
        action=str(row.get("review_action") or ""),
        block_id=str(row.get("reviewed_block_id") or "").strip(),
        relative_set_path=str(row.get("relative_set_path") or "").strip(),
        note=str(row.get("review_notes") or "").strip(),
        reviewer=str(row.get("reviewed_by") or "").strip(),
    )


def _apply_review_sheet_row(
    actions: ReviewSheetActions,
    row: _ReviewSheetRow,
) -> None:
    """Record one normalized row's action and operator metadata.

    Args:
        actions: Mutable typed result receiving the row.
        row: Normalized review-sheet decision row.
    """

    _apply_review_action(actions, row)
    if row.note:
        actions.review_notes[row.set_id] = row.note
    if row.reviewer and not actions.reviewed_by:
        actions.reviewed_by = row.reviewer


def _apply_review_action(
    actions: ReviewSheetActions,
    row: _ReviewSheetRow,
) -> None:
    """Apply one row when its action uses the canonical decision vocabulary.

    Args:
        actions: Mutable typed result receiving the decision.
        row: Normalized review-sheet row.
    """

    if row.action == "approve":
        actions.approve_set_ids.append(row.set_id)
        if row.block_id:
            actions.block_overrides[row.set_id] = row.block_id
    elif row.action == "ignore":
        actions.ignored_set_ids.append(row.set_id)
        if row.relative_set_path:
            actions.ignored_relative_set_paths.append(row.relative_set_path)
    elif row.action == "reject":
        actions.reject_set_ids.append(row.set_id)
    elif row.action == "set_block" and row.block_id:
        actions.block_overrides[row.set_id] = row.block_id
    elif row.action == "split" and row.block_id:
        _apply_split_action(actions, row)


def _apply_split_action(
    actions: ReviewSheetActions,
    row: _ReviewSheetRow,
) -> None:
    """Record split destinations and their generated approval candidate IDs."""

    split_blocks = parse_set_id_list(row.block_id)
    if not split_blocks:
        return
    actions.split_block_overrides[row.set_id] = split_blocks
    actions.approve_set_ids.extend(
        split_review_set_id(row.set_id, split_block) for split_block in split_blocks
    )


__all__ = ["ReviewSheetActions", "parse_review_sheet"]
