"""Tests for local sorted-storage alignment planning helpers."""

from __future__ import annotations

from pathlib import Path

from tests.support.align_local_sorted_to_s3_test_support import object_entry
from storage.scripts import align_local_sorted_to_s3_contracts as contracts
from storage.scripts import align_local_sorted_to_s3_planning as planning
from storage.scripts.align_local_sorted_to_s3_contracts import MovePlan
from storage.scripts.align_local_sorted_to_s3_planning import (
    plan_local_alignment,
    plan_prefix_alignment,
)
from storage.scripts.align_local_sorted_to_s3_report import PrefixMove


def test_plan_contract_and_planning_surfaces_have_direct_owners() -> None:
    """The planner must not retain moved contracts, reports, or public helper aliases."""

    assert contracts.__all__ == ["MovePlan"]
    assert planning.__all__ == ["plan_local_alignment", "plan_prefix_alignment"]
    assert MovePlan.__module__ == contracts.__name__
    for moved_name in (
        "MovePlan",
        "PrefixMove",
        "action_counts",
        "same_existing_file",
        "target_path_plan",
        "write_plan_csv",
    ):
        assert moved_name not in planning.__dict__


def test_case_normalized_exact_match_moves_to_canonical_path(tmp_path: Path) -> None:
    """Move a local file to the S3 spelling when only letter case differs."""

    local_root = tmp_path / "BLOCKS"
    local = object_entry("H2/2025-08-28/M3M/DJI_0001.JPG")
    s3 = object_entry("H2/2025-08-28/m3m/DJI_0001.JPG")

    [plan] = plan_local_alignment(local_root, [local], [s3])

    assert plan.action == "move"
    assert plan.destination == local_root / "H2/2025-08-28/m3m/DJI_0001.JPG"
    assert plan.s3_relative_path == "H2/2025-08-28/m3m/DJI_0001.JPG"


def test_unique_filename_size_match_moves_to_s3_block(tmp_path: Path) -> None:
    """Move a file to the S3 block when its name and size match exactly one object."""

    local_root = tmp_path / "BLOCKS"
    local = object_entry("H2/2025-08-28/m3m/images/DJI_0001.JPG", 12)
    s3 = object_entry("H4/2025-08-28/m3m/images/DJI_0001.JPG", 12)

    [plan] = plan_local_alignment(local_root, [local], [s3])

    assert plan.action == "move"
    assert plan.destination == local_root / "H4/2025-08-28/m3m/images/DJI_0001.JPG"
    assert plan.reason == "matched by S3 filename and size"


def test_ambiguous_filename_size_match_is_left_for_review(tmp_path: Path) -> None:
    """Leave a file unmatched when two S3 objects share its name and size."""

    local_root = tmp_path / "BLOCKS"
    local = object_entry("H2/old/DJI_0001.JPG", 12)
    s3_entries = [
        object_entry("H4/new-a/DJI_0001.JPG", 12),
        object_entry("H5/new-b/DJI_0001.JPG", 12),
    ]

    [plan] = plan_local_alignment(local_root, [local], s3_entries)

    assert plan.action == "unmatched"
    assert plan.destination is None


def test_duplicate_destination_is_planned_for_same_sized_target(tmp_path: Path) -> None:
    """Plan a duplicate when the destination already holds a file of the same size."""

    local_root = tmp_path / "BLOCKS"
    source = local_root / "H2/old/DJI_0001.JPG"
    destination = local_root / "H4/new/DJI_0001.JPG"
    source.parent.mkdir(parents=True)
    destination.parent.mkdir(parents=True)
    source.write_bytes(b"same-size")
    destination.write_bytes(b"same-size")

    [plan] = plan_local_alignment(
        local_root,
        [object_entry("H2/old/DJI_0001.JPG", 9)],
        [object_entry("H4/new/DJI_0001.JPG", 9)],
    )
    assert plan.action == "duplicate"
    assert plan.destination == destination
    assert plan.reason == "destination exists with same size"


def test_prefix_move_planning_uses_matching_folder_structure_entry() -> None:
    """Rewrite each entry under a renamed prefix and keep the rest of its path."""

    entries = [object_entry("Cd/2025-12-15/mini/images/DJI_0001.JPG", 0)]
    prefix_moves = [PrefixMove("Cd/2025-12-15/mini/images", "Ce/2025-12-15/mini/images")]

    [plan] = plan_prefix_alignment(Path("."), entries, prefix_moves)

    assert plan.action == "move"
    assert plan.source.as_posix() == "Cd/2025-12-15/mini/images/DJI_0001.JPG"
    assert plan.destination.as_posix() == "Ce/2025-12-15/mini/images/DJI_0001.JPG"
