"""Tests for local sorted-storage alignment planning helpers."""

from __future__ import annotations

from pathlib import Path

from align_local_sorted_to_s3_test_support import object_entry
from align_local_sorted_to_s3_inventory import (
    PrefixMove,
    list_folder_structure_entries,
)
from align_local_sorted_to_s3_planning import (
    apply_plans,
    plan_local_alignment,
    plan_prefix_alignment,
)


def test_case_normalized_exact_match_moves_to_canonical_path(tmp_path: Path) -> None:
    local_root = tmp_path / "BLOCKS"
    local = object_entry("H2/2025-08-28/M3M/DJI_0001.JPG")
    s3 = object_entry("H2/2025-08-28/m3m/DJI_0001.JPG")

    [plan] = plan_local_alignment(local_root, [local], [s3])

    assert plan.action == "move"
    assert plan.destination == local_root / "H2/2025-08-28/m3m/DJI_0001.JPG"
    assert plan.s3_relative_path == "H2/2025-08-28/m3m/DJI_0001.JPG"


def test_unique_filename_size_match_moves_to_s3_block(tmp_path: Path) -> None:
    local_root = tmp_path / "BLOCKS"
    local = object_entry("H2/2025-08-28/m3m/images/DJI_0001.JPG", 12)
    s3 = object_entry("H4/2025-08-28/m3m/images/DJI_0001.JPG", 12)

    [plan] = plan_local_alignment(local_root, [local], [s3])

    assert plan.action == "move"
    assert plan.destination == local_root / "H4/2025-08-28/m3m/images/DJI_0001.JPG"
    assert plan.reason == "matched by S3 filename and size"


def test_ambiguous_filename_size_match_is_left_for_review(tmp_path: Path) -> None:
    local_root = tmp_path / "BLOCKS"
    local = object_entry("H2/old/DJI_0001.JPG", 12)
    s3_entries = [
        object_entry("H4/new-a/DJI_0001.JPG", 12),
        object_entry("H5/new-b/DJI_0001.JPG", 12),
    ]

    [plan] = plan_local_alignment(local_root, [local], s3_entries)

    assert plan.action == "unmatched"
    assert plan.destination is None


def test_duplicate_destination_can_remove_old_source(tmp_path: Path) -> None:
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

    apply_plans([plan], remove_duplicates=True)

    assert not source.exists()
    assert destination.read_bytes() == b"same-size"


def test_folder_structure_entries_are_planned_against_prefix_moves(
    tmp_path: Path,
) -> None:
    folder_structure = tmp_path / "folder_structure.txt"
    folder_structure.write_text(
        "\n".join(
            [
                ".",
                "|____Cd",
                "| |____2025-12-15",
                "| | |____mini",
                "| | | |____images",
                "| | | | |____DJI_0001.JPG",
                "|____.DS_Store",
            ]
        ),
        encoding="utf-8",
    )
    entries = list_folder_structure_entries(folder_structure, include_hidden=False)
    prefix_moves = [
        PrefixMove("Cd/2025-12-15/mini/images", "Ce/2025-12-15/mini/images")
    ]

    [plan] = plan_prefix_alignment(Path("."), entries, prefix_moves)

    assert plan.action == "move"
    assert plan.source.as_posix() == "Cd/2025-12-15/mini/images/DJI_0001.JPG"
    assert plan.destination.as_posix() == "Ce/2025-12-15/mini/images/DJI_0001.JPG"
