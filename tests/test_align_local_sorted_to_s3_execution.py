"""Tests for local sorted-storage alignment filesystem execution."""

from __future__ import annotations

from pathlib import Path

from storage.scripts import align_local_sorted_to_s3_execution as execution
from storage.scripts.align_local_sorted_to_s3_contracts import MovePlan
from storage.scripts.align_local_sorted_to_s3_execution import (
    apply_plans,
    prune_empty_dirs,
    same_existing_file,
)


def test_execution_owns_local_filesystem_identity() -> None:
    """Filesystem identity belongs to execution without re-exporting the plan contract."""

    assert execution.__all__ == [
        "apply_plans",
        "move_file",
        "prune_empty_dirs",
        "same_existing_file",
    ]
    assert "MovePlan" not in execution.__dict__


def test_same_existing_file_requires_two_existing_aliases(tmp_path: Path) -> None:
    """Identity checks fail closed for missing paths and accept the same existing file."""

    path = tmp_path / "image.jpg"
    path.write_bytes(b"image")

    assert same_existing_file(path, path)
    assert not same_existing_file(path, tmp_path / "missing.jpg")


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


def test_prune_empty_dirs_keeps_non_empty_directories(tmp_path: Path) -> None:
    """Empty alignment directories are pruned without removing directories with files."""

    root = tmp_path / "BLOCKS"
    empty_leaf = root / "H2/old/images"
    kept_leaf = root / "H4/new/images"
    empty_leaf.mkdir(parents=True)
    kept_leaf.mkdir(parents=True)
    (kept_leaf / "DJI_0001.JPG").write_bytes(b"image")

    prune_empty_dirs(root)

    assert not (root / "H2").exists()
    assert kept_leaf.exists()
    assert (kept_leaf / "DJI_0001.JPG").exists()
