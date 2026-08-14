"""Regression coverage for shared storage-local filesystem mechanics."""

from __future__ import annotations

from pathlib import Path

from storage.scripts import local_files
from storage.scripts.local_files import (
    prune_empty_directories,
    same_existing_file,
    same_file_contents,
    unique_path,
)


def test_local_files_exposes_only_generic_filesystem_mechanics() -> None:
    """The shared owner excludes workflow-specific move and audit policy."""

    assert local_files.__all__ == [
        "prune_empty_directories",
        "same_existing_file",
        "same_file_contents",
        "unique_path",
    ]
    for name in ("MoveResult", "apply_plans", "move_file", "move_local_path"):
        assert name not in local_files.__dict__


def test_same_existing_file_requires_two_existing_aliases(tmp_path: Path) -> None:
    """Identity checks fail closed for missing paths and accept the same existing file."""

    path = tmp_path / "image.jpg"
    path.write_bytes(b"image")

    assert same_existing_file(path, path)
    assert not same_existing_file(path, tmp_path / "missing.jpg")


def test_same_file_contents_requires_matching_regular_file_bytes(tmp_path: Path) -> None:
    """Content checks reject directories, size changes, and same-sized byte changes."""

    left = tmp_path / "left.jpg"
    right = tmp_path / "right.jpg"
    left.write_bytes(b"image")
    right.write_bytes(b"image")
    assert same_file_contents(left, right)

    right.write_bytes(b"other")
    assert not same_file_contents(left, right)
    assert not same_file_contents(left, tmp_path)


def test_unique_path_allocates_the_first_unused_conflict_suffix(tmp_path: Path) -> None:
    """Conflict allocation keeps existing paths and advances in stable numeric order."""

    preferred = tmp_path / "image.jpg"
    preferred.write_bytes(b"preferred")
    preferred.with_name("image.jpg.conflict-001").write_bytes(b"first conflict")

    assert unique_path(preferred) == tmp_path / "image.jpg.conflict-002"
    assert unique_path(tmp_path / "unused.jpg") == tmp_path / "unused.jpg"


def test_prune_empty_directories_keeps_non_empty_directories(tmp_path: Path) -> None:
    """Empty storage branches are pruned without removing directories containing files."""

    root = tmp_path / "BLOCKS"
    empty_leaf = root / "H2/old/images"
    kept_leaf = root / "H4/new/images"
    empty_leaf.mkdir(parents=True)
    kept_leaf.mkdir(parents=True)
    (kept_leaf / "DJI_0001.JPG").write_bytes(b"image")

    prune_empty_directories(root)

    assert not (root / "H2").exists()
    assert kept_leaf.exists()
    assert (kept_leaf / "DJI_0001.JPG").exists()
