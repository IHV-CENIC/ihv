"""Own shared source/day/block grouping identity and assignment policy.

Sorted validation rows and independently analyzed unsorted media use different record and path
shapes. Both flows use this module for eligibility, stable group identities, lineage payloads,
and merged spatial-assignment policy.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import re
from typing import Any

from map.ingestion.spatial_assignment_contract import (
    BlockAssignment as _BlockAssignment,
    block_assignment_payload as _block_assignment_payload,
)
from map.ingestion.spatial_capture_boundary_policy import SINGLE_BLOCK_SOURCE_TOKENS
from map.ingestion.unsorted_intake_paths import set_id_for_path as _set_id_for_path


@dataclass(frozen=True)
class SingleBlockSourceGroup:
    """Describe one canonical source/day/block grouping identity.

    Attributes:
        source: Normalized capture-source token.
        capture_date: ISO capture day shared by all group members.
        block_id: Canonical vineyard block assigned to every member.
        set_name: Stable source/day/block set name.
        relative_set_path: Canonical report-local path for the grouped set.
        group_id: Stable identity derived from the source, day, name, and path.
        grouped_for: Consumer boundary that determines the report lineage projection.
    """

    source: str
    capture_date: str
    block_id: str
    set_name: str
    relative_set_path: str
    group_id: str
    grouped_for: str

    def lineage_payload(
        self,
        member_relative_set_paths: Sequence[str],
        *,
        member_set_ids: Sequence[str] | None = None,
    ) -> dict[str, object]:
        """Return the stable lineage payload for this grouped set.

        Args:
            member_relative_set_paths: Original member paths in deterministic order.
            member_set_ids: Optional unsorted-intake set identities aligned with the members.

        Returns:
            JSON-compatible group identity and member lineage fields.
        """

        payload: dict[str, object] = {
            "action": "group_source_media_by_day_and_block",
            "group_id": self.group_id,
            "group_kind": "single_block_source_day",
            "grouped_for": self.grouped_for,
            "source": self.source,
            "block_id": self.block_id,
            "capture_date": self.capture_date,
            "relative_set_path": self.relative_set_path,
        }
        if member_set_ids is not None:
            payload["member_set_ids"] = list(member_set_ids)
        payload["member_relative_set_paths"] = list(member_relative_set_paths)
        return payload


def single_block_group_key(
    *,
    source: object,
    capture_date: object,
    block_id: object,
    status: object,
    assigned_block_id: object | None = None,
) -> tuple[str, str, str] | None:
    """Return a canonical grouping key when a record is eligible.

    Args:
        source: Candidate capture-source token.
        capture_date: Candidate capture date.
        block_id: Field block declared by the record's grouping context.
        status: Current candidate or validation status.
        assigned_block_id: Optional independent spatial assignment used by sorted validation.

    Returns:
        Normalized ``(source, capture_date, block_id)`` values, or ``None`` when the record
        is not ready, lacks identity, uses a multi-block source, or conflicts with its spatial
        assignment.
    """

    key = (str(source or "").lower(), str(capture_date or ""), str(block_id or ""))
    assigned_block = str(assigned_block_id or "")
    if str(status or "") != "ready":
        return None
    if key[0] not in SINGLE_BLOCK_SOURCE_TOKENS or not key[1] or not key[2]:
        return None
    if assigned_block and assigned_block != key[2]:
        return None
    return key


def build_unsorted_single_block_source_group(
    *,
    source: str,
    capture_date: str,
    block_id: str,
    source_root: str,
) -> SingleBlockSourceGroup:
    """Build the canonical identity for an unsorted source/day/block group.

    Args:
        source: Normalized capture-source token.
        capture_date: ISO capture day shared by every member.
        block_id: Canonical vineyard block shared by every member.
        source_root: Relative unsorted source container retained in the report path.

    Returns:
        Stable identity for sorting reports, moves, and actions.
    """

    set_name = _set_name(source, capture_date, block_id)
    return _build_group(
        source=source,
        capture_date=capture_date,
        block_id=block_id,
        set_name=set_name,
        relative_set_path=f"{source_root}/{capture_date}/{_slug(block_id)}",
        grouped_for="sorting_reports_moves_and_actions",
    )


def build_sorted_single_block_source_group(
    *, source: str, capture_date: str, block_id: str
) -> SingleBlockSourceGroup:
    """Build the canonical identity for a sorted source/day/block group.

    Args:
        source: Normalized capture-source token.
        capture_date: ISO capture day shared by every member.
        block_id: Canonical vineyard block shared by every member.

    Returns:
        Stable identity for sorted validation and action records.
    """

    set_name = _set_name(source, capture_date, block_id)
    return _build_group(
        source=source,
        capture_date=capture_date,
        block_id=block_id,
        set_name=set_name,
        relative_set_path=f"{block_id}/{capture_date}/{source}/{set_name}",
        grouped_for="sorted_validation_and_actions",
    )


def merge_single_block_assignments(
    assignments: Sequence[Mapping[str, Any]], *, block_id: str
) -> dict[str, object]:
    """Merge member spatial evidence under one known single-block identity.

    Args:
        assignments: Member spatial-assignment payloads in report order.
        block_id: Canonical vineyard block shared by every member.

    Returns:
        Stable grouped spatial assignment with summed point evidence and member count.
    """

    assignment = _BlockAssignment(
        block_id=block_id,
        route_boundary_id=None,
        suggested_block_id=block_id,
        assignment_confidence=(
            "high"
            if all(item.get("assignment_confidence") == "high" for item in assignments)
            else "medium"
        ),
        assignment_method="single_block_source_day_group",
        point_count=sum(int(item.get("point_count") or 0) for item in assignments),
        block_counts={
            block_id: sum(
                int(_mapping(item.get("block_counts")).get(block_id) or 0)
                for item in assignments
            )
        },
        route_boundary_counts={},
        unmatched_point_count=sum(
            int(item.get("unmatched_point_count") or 0) for item in assignments
        ),
    )
    return _block_assignment_payload(assignment) | {
        "member_assignment_count": len(assignments)
    }


def _build_group(
    *,
    source: str,
    capture_date: str,
    block_id: str,
    set_name: str,
    relative_set_path: str,
    grouped_for: str,
) -> SingleBlockSourceGroup:
    """Build one immutable group after its report-specific path is known."""

    return SingleBlockSourceGroup(
        source=source,
        capture_date=capture_date,
        block_id=block_id,
        set_name=set_name,
        relative_set_path=relative_set_path,
        group_id=_set_id_for_path(source, capture_date, set_name, relative_set_path),
        grouped_for=grouped_for,
    )


def _set_name(source: str, capture_date: str, block_id: str) -> str:
    """Return the shared source/day/block set name."""

    return f"{source}-{capture_date}-{_slug(block_id)}"


def _slug(value: str) -> str:
    """Normalize a field-block label for stable set paths and names."""

    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "unknown"


def _mapping(value: Any) -> Mapping[str, Any]:
    """Return a mapping value or an empty mapping for malformed report input."""

    return value if isinstance(value, Mapping) else {}


__all__ = [
    "SingleBlockSourceGroup",
    "build_sorted_single_block_source_group",
    "build_unsorted_single_block_source_group",
    "merge_single_block_assignments",
    "single_block_group_key",
]
