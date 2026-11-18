"""Tests for local sorted-storage alignment filesystem execution."""

from __future__ import annotations

from pathlib import Path

from storage.scripts import align_local_sorted_to_s3_execution as execution
from storage.scripts.align_local_sorted_to_s3_contracts import MovePlan
from storage.scripts.align_local_sorted_to_s3_execution import apply_plans


def test_execution_owns_only_alignment_move_policy() -> None:
    """Execution excludes shared filesystem mechanics and the plan contract."""

    assert execution.__all__ == ["apply_plans", "move_file"]
    for name in ("MovePlan", "prune_empty_dirs", "same_existing_file"):
        assert name not in execution.__dict__


def test_apply_plans_removes_duplicates_when_enabled(tmp_path: Path) -> None:
    """Duplicate plans delete the old source only when explicitly enabled."""

    source = tmp_path / "BLOCKS/H2/old/DJI_0001.JPG"
    destination = tmp_path / "BLOCKS/H4/new/DJI_0001.JPG"
    source.parent.mkdir(parents=True)
    destination.parent.mkdir(parents=True)
    source.write_bytes(b"same-size")
    destination.write_bytes(b"same-size")

    apply_plans(
        [
            MovePlan(
                "duplicate",
                source,
                destination,
                "destination exists with same size",
                "H4/new/DJI_0001.JPG",
            )
        ],
        remove_duplicates=True,
    )

    assert not source.exists()
    assert destination.read_bytes() == b"same-size"
