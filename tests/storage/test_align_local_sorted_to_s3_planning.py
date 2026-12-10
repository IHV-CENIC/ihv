"""Tests for planning local sorted-storage moves from applied prefix moves."""

from __future__ import annotations

from pathlib import Path

from storage.scripts import align_local_sorted_to_s3_contracts as contracts
from storage.scripts import align_local_sorted_to_s3_planning as planning
from storage.scripts.align_local_sorted_to_s3_contracts import MovePlan
from storage.scripts.align_local_sorted_to_s3_inventory import ObjectEntry
from storage.scripts.align_local_sorted_to_s3_planning import plan_prefix_alignment
from storage.scripts.align_local_sorted_to_s3_report import PrefixMove


def test_plan_contract_and_planning_surfaces_have_direct_owners() -> None:
    """The planner must not retain moved contracts, reports, or public helper aliases."""

    assert contracts.__all__ == ["MovePlan"]
    assert planning.__all__ == ["plan_prefix_alignment"]
    assert MovePlan.__module__ == contracts.__name__
    for moved_name in (
        "MovePlan",
        "PrefixMove",
        "action_counts",
        "write_plan_csv",
    ):
        assert moved_name not in planning.__dict__


def test_prefix_move_planning_rewrites_paths_under_a_moved_prefix() -> None:
    """Rewrite each entry under a renamed prefix and keep the rest of its path."""

    entries = [ObjectEntry("Cd/2025-12-15/mini/images/DJI_0001.JPG")]
    prefix_moves = [PrefixMove("Cd/2025-12-15/mini/images", "Ce/2025-12-15/mini/images")]

    [plan] = plan_prefix_alignment(Path("."), entries, prefix_moves)

    assert plan.action == "move"
    assert plan.source.as_posix() == "Cd/2025-12-15/mini/images/DJI_0001.JPG"
    assert plan.destination.as_posix() == "Ce/2025-12-15/mini/images/DJI_0001.JPG"
